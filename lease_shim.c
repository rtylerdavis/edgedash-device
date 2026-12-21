/*
 * LD_PRELOAD shim that lets an unmodified wlroots compositor (cage) drive a
 * DRM lease obtained from KWin.
 *
 * 1. Opening EDGE_LEASE_PATH (e.g. /dev/dri/card1) returns a duplicate of the
 *    lease fd in EDGE_LEASE_FD, so the compositor's session code, which only
 *    knows how to open device paths, ends up on the lease. Through a lease fd
 *    the kernel shows only the leased CRTC, connector and plane.
 *
 * 2. The connector property "non-desktop" is reported under a different
 *    name. The Edge carries that flag on purpose so KWin leaves it alone, but a
 *    compositor seeing it would treat the output as a VR headset and refuse to
 *    draw on it; with the name hidden, wlroots never finds the property.
 *
 * 3. Every input device but the Edge's touchscreen is refused. cage opens
 *    each /dev/input/event* it may, and evdev gives every reader every
 *    event, so a user in the `input` group (as on Arch and Omarchy) would
 *    otherwise hand the dashboard the laptop's keyboard, keys typed into
 *    other windows included. A device passes only if its USB ids are listed
 *    in EDGE_TOUCH_IDS (vendor:product, comma-separated) and udev marked it
 *    a touchscreen: the same test as 71-xeneon-edge-touch.rules, which
 *    leaves out the controller's mouse emulation. Without EDGE_TOUCH_IDS
 *    every input device is refused. The test looks at the device that was
 *    opened, not at the path, so links and relative paths cannot get past it.
 *    libinput is also told that the refused ones belong to another seat, so
 *    cage passes over them instead of logging an error for each.
 *
 * 4. The touchscreen that cage may open is grabbed (EVIOCGRAB), so its
 *    events go to cage alone and the desktop, which keeps the device open
 *    too, gets none. GNOME has no setting that stops it using a
 *    touchscreen, and without the grab taps on the dashboard also click the
 *    laptop's windows. The kernel drops the grab when cage closes the device
 *    or exits, so the desktop has the touchscreen again once the kiosk stops.
 *
 * Build: gcc -shared -fPIC -O2 -Wall -o lease_shim.so lease_shim.c -ldl
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <unistd.h>

/* The character device major of /dev/input/event* (and mice, js*). */
#define INPUT_MAJOR 13

static int lease_dup(const char *path)
{
	const char *want = getenv("EDGE_LEASE_PATH");
	const char *fd = getenv("EDGE_LEASE_FD");
	if (!path || !want || !fd || strcmp(path, want) != 0)
		return -1;
	return fcntl(atoi(fd), F_DUPFD_CLOEXEC, 3);
}

/* A small file's contents, read without going through the wrappers below.
 * Returns the length, or -1. */
static ssize_t read_small(const char *path, char *buf, size_t size)
{
	int fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;
	ssize_t n = read(fd, buf, size - 1);
	close(fd);
	if (n < 0)
		return -1;
	buf[n] = '\0';
	return n;
}

/* A sysfs attribute such as id/vendor, without its newline. */
static int read_attr(const char *path, char *buf, size_t size)
{
	if (read_small(path, buf, size) < 0)
		return -1;
	buf[strcspn(buf, "\n")] = '\0';
	return 0;
}

static int listed(const char *ids, const char *id)
{
	size_t len = strlen(id);
	for (const char *p = ids;; p++) {
		const char *end = strchrnul(p, ',');
		if ((size_t)(end - p) == len && strncmp(p, id, len) == 0)
			return 1;
		if (!*end)
			return 0;
		p = end;
	}
}

static int is_edge_touchscreen(unsigned int minor)
{
	const char *ids = getenv("EDGE_TOUCH_IDS");
	char path[64], vendor[16], product[16], id[40], udev[8192];
	if (!ids || !*ids)
		return 0;
	snprintf(path, sizeof(path), "/sys/dev/char/%d:%u/device/id/vendor", INPUT_MAJOR, minor);
	if (read_attr(path, vendor, sizeof(vendor)) < 0)
		return 0;
	snprintf(path, sizeof(path), "/sys/dev/char/%d:%u/device/id/product", INPUT_MAJOR, minor);
	if (read_attr(path, product, sizeof(product)) < 0)
		return 0;
	snprintf(id, sizeof(id), "%s:%s", vendor, product);
	if (!listed(ids, id))
		return 0;
	/* udev's database entry for the device, one KEY:VALUE per line; the
	 * first line has no newline before it. */
	snprintf(path, sizeof(path), "/run/udev/data/c%d:%u", INPUT_MAJOR, minor);
	if (read_small(path, udev, sizeof(udev)) <= 0)
		return 0;
	const char *want = "E:ID_INPUT_TOUCHSCREEN=1\n";
	return strncmp(udev, want, strlen(want)) == 0 || strstr(udev, "\nE:ID_INPUT_TOUCHSCREEN=1\n");
}

/* fd, unless it is an input device other than the Edge's touchscreen, which
 * is grabbed. A failed grab keeps the device: touch still works on the
 * dashboard, and the log says why the desktop may see the touches too. */
static int guard_input(int fd)
{
	struct stat st;
	if (fd < 0 || fstat(fd, &st) != 0 || !S_ISCHR(st.st_mode) || major(st.st_rdev) != INPUT_MAJOR)
		return fd;
	if (is_edge_touchscreen(minor(st.st_rdev))) {
		if (ioctl(fd, EVIOCGRAB, 1) != 0)
			fprintf(stderr, "lease_shim: could not grab the Edge's touchscreen (%s); "
				"the desktop may get its touches too\n", strerror(errno));
		return fd;
	}
	close(fd);
	errno = EACCES;
	return -1;
}

/* libudev's, which libinput brings along. */
struct udev_device;

/* A device's udev property. libinput asks for the seat before anything else
 * and leaves out a device of another seat without a word, so that is what it
 * hears about every input device but the Edge's touchscreen. This only keeps
 * the log readable: guard_input() is what keeps cage off them. */
const char *udev_device_get_property_value(struct udev_device *device, const char *key)
{
	static const char *(*real)(struct udev_device *, const char *);
	static dev_t (*get_devnum)(struct udev_device *);
	if (!real) {
		get_devnum = dlsym(RTLD_NEXT, "udev_device_get_devnum");
		real = dlsym(RTLD_NEXT, "udev_device_get_property_value");
	}
	if (device && key && get_devnum && strcmp(key, "ID_SEAT") == 0) {
		dev_t number = get_devnum(device);
		if (major(number) == INPUT_MAJOR && !is_edge_touchscreen(minor(number)))
			return "edge-refused";
	}
	return real(device, key);
}

static mode_t mode_arg(int flags, va_list ap)
{
	return (flags & (O_CREAT | O_TMPFILE)) ? va_arg(ap, mode_t) : 0;
}

#define WRAP_OPEN(name)                                                     \
	int name(const char *path, int flags, ...)                          \
	{                                                                   \
		static int (*real)(const char *, int, ...);                 \
		int fd = lease_dup(path);                                   \
		if (fd >= 0)                                                \
			return fd;                                          \
		va_list ap;                                                 \
		va_start(ap, flags);                                        \
		mode_t mode = mode_arg(flags, ap);                          \
		va_end(ap);                                                 \
		if (!real)                                                  \
			real = dlsym(RTLD_NEXT, #name);                     \
		return guard_input(real(path, flags, mode));              \
	}

#define WRAP_OPENAT(name)                                                   \
	int name(int dirfd, const char *path, int flags, ...)               \
	{                                                                   \
		static int (*real)(int, const char *, int, ...);            \
		int fd = lease_dup(path);                                   \
		if (fd >= 0)                                                \
			return fd;                                          \
		va_list ap;                                                 \
		va_start(ap, flags);                                        \
		mode_t mode = mode_arg(flags, ap);                          \
		va_end(ap);                                                 \
		if (!real)                                                  \
			real = dlsym(RTLD_NEXT, #name);                     \
		return guard_input(real(dirfd, path, flags, mode));       \
	}

WRAP_OPEN(open)
WRAP_OPEN(open64)
WRAP_OPENAT(openat)
WRAP_OPENAT(openat64)

/* _FORTIFY_SOURCE builds call these when the flags are not compile-time known. */
#define WRAP_OPEN_2(name)                                                   \
	int name(const char *path, int flags)                               \
	{                                                                   \
		static int (*real)(const char *, int);                      \
		int fd = lease_dup(path);                                   \
		if (fd >= 0)                                                \
			return fd;                                          \
		if (!real)                                                  \
			real = dlsym(RTLD_NEXT, #name);                     \
		return guard_input(real(path, flags));                    \
	}

WRAP_OPEN_2(__open_2)
WRAP_OPEN_2(__open64_2)

/*
 * The lease fd arrives inheritable so the compositor can receive it. Mark it
 * close-on-exec once loaded, so the apps the compositor launches never get it.
 */
__attribute__((constructor)) static void protect_lease_fd(void)
{
	const char *fd = getenv("EDGE_LEASE_FD");
	if (fd)
		fcntl(atoi(fd), F_SETFD, FD_CLOEXEC);
}

/* The leading fields of libdrm's drmModePropertyRes. */
struct prop_head {
	uint32_t prop_id;
	uint32_t flags;
	char name[32];
};

void *drmModeGetProperty(int fd, uint32_t property_id)
{
	static void *(*real)(int, uint32_t);
	if (!real)
		real = dlsym(RTLD_NEXT, "drmModeGetProperty");
	struct prop_head *prop = real(fd, property_id);
	if (prop && strcmp(prop->name, "non-desktop") == 0)
		memcpy(prop->name, "edge-hidden", sizeof("edge-hidden"));
	return prop;
}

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
 * Build: gcc -shared -fPIC -O2 -Wall -o lease_shim.so lease_shim.c -ldl
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int lease_dup(const char *path)
{
	const char *want = getenv("EDGE_LEASE_PATH");
	const char *fd = getenv("EDGE_LEASE_FD");
	if (!path || !want || !fd || strcmp(path, want) != 0)
		return -1;
	return fcntl(atoi(fd), F_DUPFD_CLOEXEC, 3);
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
		return real(path, flags, mode);                             \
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
		return real(dirfd, path, flags, mode);                      \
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
		return real(path, flags);                                   \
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

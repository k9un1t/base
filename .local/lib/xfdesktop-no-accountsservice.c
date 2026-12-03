/* xfdesktop-no-accountsservice: stop xfdesktop copying every wallpaper change into
 * AccountsService (the login screen's BackgroundFile).
 *
 * xfdesktop 4.20 does that on each backdrop change of the primary monitor: two blocking
 * system-bus calls, a polkit check and a file write in /var/lib/AccountsService. With the
 * animated wallpaper (kuromi-live-wallpaper, 10 frames a second) that kept accounts-daemon,
 * polkit, lightdm and the Ayatana keyboard indicator busy and wrote to the system drive non-stop.
 *
 * Loaded into xfdesktop only (LD_PRELOAD in the session's xfdesktop command). It makes the
 * FindUserByName lookup fail; xfdesktop treats that failure silently (DBG only) and returns,
 * so the Set call never happens. Every other D-Bus call passes straight through.
 *
 * Build: gcc -shared -fPIC -O2 -o xfdesktop-no-accountsservice.so xfdesktop-no-accountsservice.c
 * Undo:  set the session's xfdesktop command back to plain "xfdesktop" (see kuromi notes).
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>

typedef void GDBusConnection, GVariant, GVariantType, GCancellable;
typedef struct { unsigned int domain; int code; char *message; } GError;
typedef GVariant *(*call_sync_fn)(GDBusConnection *, const char *, const char *, const char *,
                                  const char *, GVariant *, const GVariantType *, int, int,
                                  GCancellable *, GError **);

GVariant *g_dbus_connection_call_sync(GDBusConnection *conn, const char *bus_name,
                                      const char *object_path, const char *interface_name,
                                      const char *method_name, GVariant *parameters,
                                      const GVariantType *reply_type, int flags, int timeout_msec,
                                      GCancellable *cancellable, GError **error)
{
    static call_sync_fn real;
    if (!real)
        real = (call_sync_fn)dlsym(RTLD_NEXT, "g_dbus_connection_call_sync");

    if (interface_name && method_name && strcmp(interface_name, "org.freedesktop.Accounts") == 0
        && strcmp(method_name, "FindUserByName") == 0) {
        /* the real call would sink the floating parameters: do it here so nothing leaks */
        GVariant *(*ref_sink)(GVariant *) = dlsym(RTLD_DEFAULT, "g_variant_ref_sink");
        void (*unref)(GVariant *) = dlsym(RTLD_DEFAULT, "g_variant_unref");
        if (parameters && ref_sink && unref)
            unref(ref_sink(parameters));
        /* xfdesktop frees and reads the GError, so hand back a real one */
        void (*set_error)(GError **, unsigned int, int, const char *) =
            dlsym(RTLD_DEFAULT, "g_set_error_literal");
        unsigned int (*quark)(const char *) = dlsym(RTLD_DEFAULT, "g_quark_from_static_string");
        if (error && set_error && quark)
            set_error(error, quark("xfdesktop-no-accountsservice"), 1,
                      "AccountsService background sync disabled");
        return NULL;
    }
    return real(conn, bus_name, object_path, interface_name, method_name, parameters,
                reply_type, flags, timeout_msec, cancellable, error);
}

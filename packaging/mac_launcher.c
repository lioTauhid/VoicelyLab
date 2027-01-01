/* The program inside the Mac app.

   It loads Python into its own process instead of starting another program. macOS then sees one real app: the
   microphone question names it, and the Dock shows its icon. Built by build_app.py; finds everything at run
   time, so the app or the project folder can be moved. */

#include <dlfcn.h>
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int explain(const char *text) {
    char script[1024];
    snprintf(script, sizeof script, "display alert \"The app cannot start\" message \"%s\" as critical", text);
    execl("/usr/bin/osascript", "osascript", "-e", script, (char *)NULL);
    return 1;
}

int main(int count, char **given) {
    char raw[PATH_MAX], path[PATH_MAX], root[PATH_MAX], library[PATH_MAX], python[PATH_MAX];
    uint32_t size = sizeof raw;
    if (_NSGetExecutablePath(raw, &size) != 0 || !realpath(raw, path)) return 1;
    char *contents = strdup(dirname(strdup(dirname(path)))); /* VoicelyLab.app/Contents/MacOS/<this program> */

    /* An app that was built to be handed on has all it needs inside. */
    snprintf(root, sizeof root, "%s/Resources", contents);
    snprintf(library, sizeof library, "%s/python/lib/libpython3.12.dylib", root);
    snprintf(python, sizeof python, "%s/python/bin/python3.12", root);
    if (access(library, R_OK) != 0) {
        /* The other kind stands in the project folder and runs what is there. */
        char line[PATH_MAX + 16], home[PATH_MAX] = "";
        snprintf(root, sizeof root, "%s", dirname(strdup(dirname(contents))));
        snprintf(python, sizeof python, "%s/.venv/pyvenv.cfg", root);
        FILE *config = fopen(python, "r");
        if (!config)
            return explain("It is not set up on this Mac yet. Open setup-mac.command, which is in the same folder as this app.");
        while (fgets(line, sizeof line, config))
            if (sscanf(line, "home = %1023[^\n]", home) == 1) break;
        fclose(config);
        snprintf(library, sizeof library, "%s/../lib/libpython3.12.dylib", home);
        snprintf(python, sizeof python, "%s/.venv/bin/python", root);
    }

    void *handle = chdir(root) == 0 ? dlopen(library, RTLD_NOW | RTLD_GLOBAL) : NULL;
    int (*run)(int, char **) = handle ? (int (*)(int, char **))dlsym(handle, "Py_BytesMain") : NULL;
    if (!run)
        return explain("Its Python is missing. Open setup-mac.command, which is in the same folder as this app.");

    setenv("KONTHO_MAC_APP", "1", 1);
    setenv("PYTHONUTF8", "1", 1);
    setenv("PYTHONNOUSERSITE", "1", 1); /* libraries of another Python on this Mac could be other versions */
    unsetenv("PYTHONHOME");
    unsetenv("PYTHONPATH");
    char **arguments = calloc(count + 3, sizeof *arguments);
    if (!arguments) return 1;
    arguments[0] = python, arguments[1] = "-m", arguments[2] = "kontholab";
    for (int i = 1; i < count; i++) arguments[i + 2] = given[i];
    return run(count + 2, arguments);
}

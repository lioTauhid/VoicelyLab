/* The program inside the Mac app.

   It loads the project's Python into its own process instead of starting another program.
   macOS then sees one real app: the microphone question names it, and the Dock shows its icon.
   Built by build_mac_app.sh; finds everything at run time, so the project folder can be moved. */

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

int main(void) {
    char raw[PATH_MAX], path[PATH_MAX], line[PATH_MAX + 16], home[PATH_MAX] = "";
    uint32_t size = sizeof raw;
    if (_NSGetExecutablePath(raw, &size) != 0 || !realpath(raw, path)) return 1;

    /* <project>/VoicelyLab.app/Contents/MacOS/<this program> */
    char *project = path;
    for (int i = 0; i < 4; i++) project = strdup(dirname(project));
    if (chdir(project) != 0) return 1;

    FILE *config = fopen(".venv/pyvenv.cfg", "r");
    if (!config)
        return explain("It is not set up on this Mac yet. Open setup-mac.command, which is in the same folder as this app.");
    while (fgets(line, sizeof line, config))
        if (sscanf(line, "home = %1023[^\n]", home) == 1) break;
    fclose(config);

    char library[PATH_MAX], python[PATH_MAX];
    snprintf(library, sizeof library, "%s/../lib/libpython3.12.dylib", home);
    snprintf(python, sizeof python, "%s/.venv/bin/python", project);
    void *handle = dlopen(library, RTLD_NOW | RTLD_GLOBAL);
    int (*run)(int, char **) = handle ? (int (*)(int, char **))dlsym(handle, "Py_BytesMain") : NULL;
    if (!run)
        return explain("Its Python is missing. Open setup-mac.command, which is in the same folder as this app.");

    setenv("KONTHO_MAC_APP", "1", 1);
    setenv("PYTHONUTF8", "1", 1);
    char *arguments[] = {python, "-m", "kontholab", NULL};
    return run(3, arguments);
}

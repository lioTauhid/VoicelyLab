/* VoicelyLab.exe, the program inside the Windows app.

   It loads Python into its own process instead of starting another program. So the taskbar, the Start menu and the
   Task Manager show one real app with its own icon. Python and the app's sources are in the same folder. Built by
   build_app.py. */

#include <windows.h>
#include <shellapi.h>
#include <stdlib.h>
#include <wchar.h>

#define LONGEST 32768 /* characters in a path */

static int explain(const wchar_t *text) {
    MessageBoxW(NULL, text, L"The app cannot start", MB_OK | MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE self, HINSTANCE before, PWSTR line, int show) {
    (void)self, (void)before, (void)line, (void)show;
    static wchar_t program[LONGEST], folder[LONGEST], library[LONGEST + 16];
    DWORD length = GetModuleFileNameW(NULL, program, LONGEST);
    if (length == 0 || length >= LONGEST) return explain(L"Its folder could not be found.");
    wcscpy(folder, program);
    *wcsrchr(folder, L'\\') = L'\0';
    swprintf(library, LONGEST + 16, L"%ls\\python312.dll", folder);

    /* Another Python on this computer may have left settings behind that point to its own files. */
    SetEnvironmentVariableW(L"PYTHONHOME", NULL);
    SetEnvironmentVariableW(L"PYTHONPATH", NULL);
    SetEnvironmentVariableW(L"PYTHONNOUSERSITE", L"1"); /* for the processes that the app starts */
    _wputenv(L"PYTHONHOME="); /* for this one, whose Python reads the C library's copy */
    _wputenv(L"PYTHONPATH=");

    HMODULE python = SetCurrentDirectoryW(folder) ? LoadLibraryExW(library, NULL, LOAD_WITH_ALTERED_SEARCH_PATH) : NULL;
    int (*run)(int, wchar_t **) = python ? (int (*)(int, wchar_t **))(void *)GetProcAddress(python, "Py_Main") : NULL;
    if (!run) return explain(L"Some of its files are missing. Install it again.");

    int given = 0;
    wchar_t **words = CommandLineToArgvW(GetCommandLineW(), &given);
    wchar_t *first[] = {program, L"-s", L"-X", L"utf8", L"-m", L"kontholab"};
    int count = sizeof first / sizeof *first;
    wchar_t **arguments = calloc(count + given + 1, sizeof *arguments);
    if (!words || !arguments) return 1;
    for (int i = 0; i < count; i++) arguments[i] = first[i];
    for (int i = 1; i < given; i++) arguments[count++] = words[i];
    return run(count, arguments);
}

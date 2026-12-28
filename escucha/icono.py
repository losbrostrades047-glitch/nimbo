"""Icono de Nimbo junto al reloj, con menú, y atajo de teclado Ctrl+Alt+N."""
import ctypes
import threading
import time
from ctypes import wintypes

user32, shell32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("shell32")
PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
AVISO, ATAJO, ORDEN, DESTRUIR = 0x8001, 0x312, 0x111, 0x2


class CLASE(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", wintypes.HINSTANCE), ("icono", wintypes.HANDLE),
                ("cursor", wintypes.HANDLE), ("fondo", wintypes.HANDLE), ("menu", wintypes.LPCWSTR), ("nombre", wintypes.LPCWSTR)]


class DATOS(ctypes.Structure):
    _fields_ = [("tam", wintypes.DWORD), ("hwnd", wintypes.HWND), ("id", wintypes.UINT), ("flags", wintypes.UINT), ("aviso", wintypes.UINT),
                ("icono", wintypes.HANDLE), ("texto", wintypes.WCHAR * 128), ("estado", wintypes.DWORD), ("mascara", wintypes.DWORD),
                ("info", wintypes.WCHAR * 256), ("version", wintypes.UINT), ("titulo", wintypes.WCHAR * 64), ("infoflags", wintypes.DWORD),
                ("guid", ctypes.c_ubyte * 16), ("globo", wintypes.HANDLE)]


user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HANDLE,
                                   wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadImageW.restype = user32.CreatePopupMenu.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.AppendMenuW.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [wintypes.HANDLE]
user32.SetForegroundWindow.argtypes = user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(DATOS)]


class Icono:
    """menu: lista de (texto, función, marcado); marcado es None o una función que devuelve si lleva marca."""

    def __init__(self, archivo, abrir, menu, anotar):
        self.archivo, self.abrir, self.menu, self.anotar = str(archivo), abrir, menu, anotar
        self.datos = None
        threading.Thread(target=self._vivir, daemon=True).start()

    def _vivir(self):
        try:
            self.proc = PROC(self._mensaje)     # se guarda: Windows lo llamará mientras viva la ventana
            clase = CLASE(proc=self.proc, nombre="NimboIcono")
            user32.RegisterClassW(ctypes.byref(clase))
            hwnd = user32.CreateWindowExW(0, "NimboIcono", "Nimbo", 0, 0, 0, 0, 0, None, None, None, None)
            if not hwnd:
                raise OSError("no se ha creado")
            self.renacer = user32.RegisterWindowMessageW("TaskbarCreated")   # el Explorador se ha reiniciado
            icono = user32.LoadImageW(None, self.archivo, 1, 0, 0, 0x50)
            self.datos = DATOS(ctypes.sizeof(DATOS), hwnd, 1, 7, AVISO, icono, "Nimbo: di «Nimbo, despierta», da dos palmadas o pulsa Ctrl+Alt+N")
            for _ in range(30):     # al iniciar sesión, la barra puede tardar en existir
                if shell32.Shell_NotifyIconW(0, ctypes.byref(self.datos)):
                    break
                time.sleep(2)
            if not user32.RegisterHotKey(hwnd, 1, 0x4003, ord("N")):
                self.anotar("Ctrl+Alt+N ya lo usa otro programa")
            m = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(m))
                user32.DispatchMessageW(ctypes.byref(m))
        except OSError as e:
            self.anotar(f"Sin icono: {e}")

    def avisar(self, texto, titulo="Nimbo"):
        """Notificación de Windows. Al pulsarla se abre Nimbo."""
        if self.datos:
            d = DATOS.from_buffer_copy(self.datos)
            d.flags, d.info, d.titulo, d.infoflags, d.globo = 0x17, texto[:250], titulo[:60], 0x24, self.datos.icono
            shell32.Shell_NotifyIconW(1, ctypes.byref(d))

    def quitar(self):
        if self.datos:
            shell32.Shell_NotifyIconW(2, ctypes.byref(self.datos))

    def _mensaje(self, hwnd, mensaje, w, l):
        if mensaje == ATAJO or mensaje == AVISO and l in (0x202, 0x405):     # clic izquierdo o en la notificación
            threading.Thread(target=self.abrir, daemon=True).start()
        elif mensaje == AVISO and l == 0x205:                       # clic derecho
            self._desplegar(hwnd)
        elif mensaje == getattr(self, "renacer", None) and self.datos:
            shell32.Shell_NotifyIconW(0, ctypes.byref(self.datos))
        else:
            return user32.DefWindowProcW(hwnd, mensaje, w, l)
        return 0

    def _desplegar(self, hwnd):
        menu, punto = user32.CreatePopupMenu(), wintypes.POINT()
        for i, (texto, _, marcado) in enumerate(self.menu, 1):
            user32.AppendMenuW(menu, 8 if marcado and marcado() else 0, i, texto)
        user32.GetCursorPos(ctypes.byref(punto))
        user32.SetForegroundWindow(hwnd)
        elegido = user32.TrackPopupMenu(menu, 0x100, punto.x, punto.y, 0, hwnd, None)
        user32.DestroyMenu(menu)
        if elegido:
            threading.Thread(target=self.menu[elegido - 1][1], daemon=True).start()

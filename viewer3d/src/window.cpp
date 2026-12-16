// See window.h.
#include "window.h"

#include <algorithm>
#include <osgViewer/api/Win32/GraphicsWindowWin32>

namespace fc3d {

static const wchar_t* kWindowClass = L"FlightCore3DView";

HWND createHiddenWindow(int width, int height) {
    HINSTANCE instance = GetModuleHandleW(nullptr);
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.style = CS_OWNDC;
    wc.lpfnWndProc = DefWindowProcW;  // OSG replaces this once the context exists
    wc.hInstance = instance;
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.lpszClassName = kWindowClass;
    RegisterClassExW(&wc);  // fails harmlessly if already registered

    RECT rect{0, 0, width, height};
    AdjustWindowRect(&rect, WS_OVERLAPPEDWINDOW, FALSE);
    return CreateWindowExW(0, kWindowClass, L"FlightCore 3D View",
                           WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS, CW_USEDEFAULT, CW_USEDEFAULT,
                           rect.right - rect.left, rect.bottom - rect.top, nullptr, nullptr, instance, nullptr);
}

osg::ref_ptr<osg::GraphicsContext> createContext(HWND hwnd, bool vsync) {
    RECT client{};
    GetClientRect(hwnd, &client);
    osg::ref_ptr<osg::GraphicsContext::Traits> traits = new osg::GraphicsContext::Traits;
    traits->x = 0;
    traits->y = 0;
    traits->width = std::max<int>(1, client.right - client.left);
    traits->height = std::max<int>(1, client.bottom - client.top);
    traits->windowDecoration = false;
    traits->doubleBuffer = true;
    traits->vsync = vsync;
    traits->depth = 24;
    traits->stencil = 8;
    traits->inheritedWindowData = new osgViewer::GraphicsWindowWin32::WindowData(hwnd);
    return osg::GraphicsContext::createGraphicsContext(traits.get());
}

}  // namespace fc3d

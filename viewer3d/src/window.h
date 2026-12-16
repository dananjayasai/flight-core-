// The viewer's own native Win32 window and the OpenGL context OSG renders
// into. The window starts hidden: FlightCore embeds it in its Qt frame
// (QWindow::fromWinId), or tells the viewer to show it on its own
// ("standalone").
#pragma once
#include <windows.h>

#include <osg/GraphicsContext>
#include <osg/ref_ptr>

namespace fc3d {

// Registers the "FlightCore3DView" window class once and creates a hidden,
// resizable top-level window whose client area is width x height pixels.
// CS_OWNDC gives it the private device context OpenGL needs. Returns
// nullptr on failure.
HWND createHiddenWindow(int width, int height);

// Creates OSG's Win32 graphics context on hwnd (OSG subclasses the window
// procedure, so resize, mouse and key messages reach osgViewer). 24-bit
// depth, 8-bit stencil, double-buffered; vsync on for normal use, off for
// the self-test's frame timing. nullptr on failure.
osg::ref_ptr<osg::GraphicsContext> createContext(HWND hwnd, bool vsync);

}  // namespace fc3d

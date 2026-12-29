# Live Wallpaper Animator

A dark-themed Windows app that turns your images and videos into animated desktop wallpapers. Built with Python, Tkinter and pygame.

## Features
- Image and video wallpapers (videos loop without sound)
- Motion for still pictures: Alive, Wind, Breathe, Flowing water, Drifting sky, Glow
- Motion arrows and a keep-still brush
- Weather and extra effects
- Slideshow through your library
- Pauses when a window covers the screen, or optionally on battery
- 15, 24 or 30 FPS
- Library with search, four thumbnail sizes and a zoomable viewer
- Settings saved for each wallpaper
- Drag or auto arrange monitors, then apply the layout to Windows
- Copy colours from one monitor to the others
- AI enhancement for small pictures, processed on your own PC
- Optional desktop icon, Start menu entry, tray icon and start with Windows

## Requirements
- Windows 10 or 11
- Python 3, added to PATH

## Install
Run `Install.bat`, choose your options and click **Install**. An internet connection is needed the first time.

To run without installing, use `Wallpaper_Motion.bat`.

## Uninstall
Close the app, run `Uninstall.bat` and click **Uninstall**. Your settings and library are kept unless you choose to delete them.

## Project layout
```
├── Install.bat
├── Uninstall.bat
├── Wallpaper_Motion.bat
├── README.txt
├── app/       program code
└── assets/    icon, AI model and its licence
```

## Credits
AI upscaling uses the [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) general x4 model, converted to ONNX. See `assets/upscale_LICENSE.txt`.

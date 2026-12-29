# Live Wallpaper Animator

A dark-themed Windows app that turns your images and videos into animated desktop wallpapers. Built with Python, Tkinter and pygame.

## Features
- Image and video wallpapers (videos loop without sound)
- Monitor previews: select a screen and change its wallpaper
- Drag monitors to rearrange them, then apply the layout to Windows
- Library with search, four thumbnail sizes and a zoomable viewer
- Effects and settings saved for each wallpaper
- Alive effect, motion arrows and a keep-still brush
- Brightness, contrast, saturation and speed controls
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
├── app/       program code
└── assets/    icon, AI model and its licence
```

## Credits
AI upscaling uses the [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) general x4 model, converted to ONNX. See `assets/upscale_LICENSE.txt`.

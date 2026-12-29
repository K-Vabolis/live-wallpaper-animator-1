# Live Wallpaper Animator

A dark-themed Windows app that turns your images and videos into animated desktop wallpapers. Built with Python, Tkinter and pygame.

## Features
- Image and video wallpapers (videos loop without sound)
- **Alive** effect: shapes sway, soft areas swirl and mist drifts through still pictures
- **Motion arrows:** right-drag to choose which way parts of a picture flow
- **Keep still brush:** left-drag over anything that shouldn't move
- **Copy colours:** match your other monitors to the colours and tones of one you choose
- Small still pictures are enhanced automatically with AI upscaling, on your own PC
- Live preview that updates as you tick effects
- Choose one monitor or several, each at its own resolution
- Same or different pictures, videos and effects per monitor
- Auto mode picks effects for each picture (videos play without added effects)
- Saved library, so files stay even if the original is deleted
- View and download your current Windows desktop wallpaper

## Supported files
- **Images:** PNG, JPG, JPEG, BMP, GIF, WEBP
- **Videos:** MP4, MKV, WEBM, MOV, AVI, WMV, M4V

## Effects
- **Motion:** Alive, Parallax, Breathing zoom, Slow pan, Camera shake, Wavy, Water ripple, Heat haze
- **Weather:** Rain, Wavy rain, Snow, Fireflies, Embers, Bubbles, Falling leaves, Shooting stars
- **Extras:** Lightning, Fog, Light rays, Colour pulse, Vignette

## Requirements
- Windows 10 or 11
- Python 3, added to PATH
- Pillow, pygame-ce and opencv-python-headless (installed automatically on first run)

## How to run
1. Run `Wallpaper_Motion.bat`
2. Click **Browse image / video** and tick your effects
3. Optional: click **Motion arrows...** to direct the movement
4. Optional: under **Copy colours from**, pick a monitor
5. Choose your monitors and click **Set as wallpaper**

Click **Stop wallpaper** to return to your normal desktop.

## Performance
Alive and motion arrows use more processor power than the other effects. If playback stutters, use fewer effects.

## Credits
AI upscaling uses the [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) general x4 model, converted to ONNX. See `upscale_LICENSE.txt`.

# Live Wallpaper Animator

A dark-themed Windows app that turns your images and videos into animated desktop wallpapers. Built with Python, Tkinter and pygame.

## Features
- Image and video wallpapers (videos loop without sound)
- Small still pictures are enhanced automatically with AI upscaling, on your own PC
- Live preview that updates as you tick effects
- Choose one monitor or several, each at its own resolution
- Same or different pictures, videos and effects per monitor
- Auto mode picks effects based on the picture's colours (videos play as they are)
- Saved library, so files stay even if the original is deleted
- View and download your current Windows desktop wallpaper

## Supported files
- **Images:** PNG, JPG, JPEG, BMP, GIF, WEBP
- **Videos:** MP4, MKV, WEBM, MOV, AVI, WMV, M4V

## Effects
- **Motion:** Parallax, Breathing zoom, Slow pan, Camera shake, Wavy, Water ripple, Heat haze
- **Weather:** Rain, Wavy rain, Snow, Fireflies, Embers, Bubbles, Falling leaves, Shooting stars
- **Extras:** Lightning, Fog, Light rays, Colour pulse, Vignette

## Requirements
- Windows 10 or 11
- Python 3, added to PATH
- Pillow, pygame-ce and opencv-python-headless (installed automatically on first run)

## How to run
1. Run `Wallpaper_Motion.bat`
2. Click **Browse image / video** and tick your effects
3. Choose your monitors and click **Set as wallpaper**

Click **Stop wallpaper** to return to your normal desktop.

## Credits
AI upscaling uses the [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) general x4 model, converted to ONNX. See `upscale_LICENSE.txt`.

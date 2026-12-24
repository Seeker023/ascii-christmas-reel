# ASCII Christmas Reel

Procedural Python renderer that compiles a vertical **1080×1920 @ 30 FPS** Instagram Reel combining:

1. **Snowy ASCII Christmas tree** with twinkling fairy-light halos, curved snowy horizon & glowing star
2. **Smooth camera pan** down to a studio-lit woven linen envelope with a glossy crimson heart wax seal (rendered in crisp `8×12` true-color ASCII)
3. **Smooth flap opening** revealing an **antique parchment letter card** with drop shadow, gold/crimson filigree & serif typewriter text:
   > **Merry Christmas**
   > *Heroine of My Nightmares*
4. **Option A transition** — letter gently fades into midnight black while a **crimson velvet rose** grows upward (stem → leaves/calyx → radial blooming petals)
5. **VS Code–style live editor panel** docked along the bottom showing syntax-highlighted code typed line-by-line

## Requirements

- Python 3.10+
- `ffmpeg` on `PATH`
- Python packages listed in `requirements.txt`

## Usage

```powershell
pip install -r requirements.txt

# Generate keyframe PNG previews
python christmas_reel_v3.py --preview

# Render the full 1080x1920 MP4 (with bottom live code editor)
python christmas_reel_v3.py

# Render fullscreen without the bottom editor panel
python christmas_reel_v3.py --no-editor --out merry_christmas_reel_fullscreen.mp4
```

## Muxing Audio

```powershell
ffmpeg -y -i merry_christmas_reel_v3_ascii.mp4 -ss 00:01:08 -i track.mp3 `
  -map 0:v:0 -map 1:a:0 -c:v copy `
  -af "afade=t=in:st=0:d=0.35,afade=t=out:st=16.3:d=1.2" `
  -c:a aac -b:a 192k -shortest -movflags +faststart merry_christmas_reel_final.mp4
```

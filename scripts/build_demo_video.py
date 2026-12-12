"""Build the narrated demo video (deliverables/Demo_Video.mp4).

    python scripts/build_demo_video.py

Scenes are composed from the real UI screenshots (deliverables/screenshots/)
with a heading + caption band, voiced by an AI neural voice (edge-tts),
and assembled with ffmpeg (imageio-ffmpeg binary, no system ffmpeg needed).
Target length is about 5 minutes, inside the 10-minute limit.
"""

import asyncio
import subprocess
import textwrap
from pathlib import Path

import edge_tts
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deliverables"
SHOTS = OUT / "screenshots"
SCENES = OUT / "video_scenes"
AUDIO = OUT / "video_audio"
WORK = OUT / "video_work"
for d in (SCENES, AUDIO, WORK):
    d.mkdir(parents=True, exist_ok=True)

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = "en-US-ChristopherNeural"
W, H = 1280, 720

# (screenshot or None for title scene, heading, caption, narration)
SCENE_LIST = [
    (
        None,
        "Automated Attendance via Face Recognition",
        "BSCS 5 · Complex Computing Problem · Bahria University Lahore",
        "Hello. This is our automated attendance system, built for the Complex Computing "
        "Problem in Artificial Intelligence. A teacher uploads a class photo, or points a "
        "camera at the class, and enrolled students are marked present automatically, with "
        "checks against cheating. In this short demo we will show how it works, how we tested "
        "it, and where its limits are.",
    ),
    (
        "01_dashboard.png",
        "One dashboard for the teacher",
        "Students, templates, sessions and the review queue at a glance",
        "This is the dashboard. The teacher can see how many students are enrolled, how many "
        "face templates are stored, and how many marks still need review. Everything runs "
        "locally on one laptop. There is no cloud, and no photo ever leaves the machine.",
    ),
    (
        "02_students.png",
        "Enrollment is per course — and photos are optional",
        "Embeddings only, never raw faces · manual-only students have no template",
        "Enrollment is tied to a course. Each student joins a course roster, with three to "
        "fifteen photos, or with no photos at all. From each photo the system stores only a "
        "128-number embedding, never the image itself. And a student who does not want their "
        "picture used is added as manual only. They still get attendance, marked by hand, "
        "and can never be matched by the camera.",
    ),
    (
        "03_courses_sessions.png",
        "Courses and sessions",
        "Create a new course right inside the new-session form · clear or delete for a fresh start",
        "Courses here include AI, DAA, OS, CA and TA. A session is one class meeting, "
        "identified by course, date and start time. If the teacher needs a new course, they "
        "create it right inside this form and it is selected automatically. Old sessions can "
        "be cleared or deleted, so a fresh start is one click.",
    ),
    (
        "05_mark_result.png",
        "Marking from class photos",
        "9 faces found · 5 marked · 4 already marked · 0 unknown",
        "Now the main flow. The teacher selects a session and drops in class photos, here two "
        "photos. YuNet finds every face, SFace turns each face into 128 numbers, and the "
        "system compares them against the templates of this course only. Nine faces were "
        "found. Five students were marked. Four were already marked from the first photo, so "
        "they are reported as duplicates, not marked twice. The number next to each name is "
        "the similarity score. Green is confident, amber means marked but needs review, and "
        "below point four eight a face is unknown and is never marked.",
    ),
    (
        "06_mark_manual.png",
        "Manual register — the fair fallback",
        "Whole roster on screen · present / absent per student · clear one entry or the session",
        "If a face is missed, or a student opted out of photos, the manual register lists the "
        "whole roster. One click marks a student present or absent. One bin icon clears a "
        "single entry, and the session can be cleared completely. Every manual change is "
        "written to an audit log, so corrections are accountable.",
    ),
    (
        "07_mark_live.png",
        "Live camera attendance — with anti-spoofing",
        "Marked when they appear in frame · printed photos and phone screens are blocked",
        "The live camera mode watches the class and marks enrolled students as they appear. "
        "But it is protected. Every face must pass two anti-spoofing checks, texture analysis "
        "and a neural model trained on spoof data, and it must pass in two consecutive frames, "
        "about two seconds. Earlier, we found a real bug: showing a phone photo of an enrolled "
        "student to this camera marked them present, because there was no liveness check in "
        "live mode. That gate is now in place, and you will see it work next.",
    ),
    (
        "09_liveness_print_verdict.png",
        "Spoof attempt: blocked",
        "A real printed-photo attack capture (CASIA-FASD) — judged spoof, not marked",
        "This is the spoof test. The system checks a real printed-photo attack capture from the "
        "public CASIA-FASD dataset, where printed photos were photographed by a camera. The "
        "face is judged a printed photo suspected, with a very low real-face score, and it "
        "would not be marked. The same combined check runs automatically in live camera mode, "
        "so holding a printout or a phone screen to the camera is blocked and shown to the "
        "teacher, instead of silently marking someone present.",
    ),
    (
        "12_evaluation.png",
        "Measured, not just demonstrated",
        "EER 0% at threshold 0.48 on our sample · 0 wrong identities · ~10 ms to embed a face",
        "We measured the system instead of only demoing it. On sixty-four genuine and two "
        "hundred fifty-six impostor pairs, the equal error rate is zero percent at our chosen "
        "threshold, zero were identified wrongly, and all eight stranger faces were rejected. "
        "Detection takes about one hundred thirty milliseconds per photo, embedding about ten "
        "milliseconds per face, on an ordinary laptop. Robustness tests show blur and tiny "
        "faces cause misses, which go to manual review, never wrong matches.",
    ),
    (
        None,
        "Our recommendation: supervised pilot",
        "Deploy with conditions — consent, teacher review, manual fallback · not unattended yet",
        "Our honest conclusion: the system works, but it is not ready to run unattended. It "
        "was tested with only a handful of students, not the thirty to fifty required, and our "
        "spoof samples are simulations, not real printed photos and phone screens. So our "
        "recommendation is a supervised pilot, with consent forms, a teacher reviewing the "
        "queue, and a manual fallback for every student. That is the design we would defend. "
        "Thank you for watching.",
    ),
]


def font(size, bold=False):
    name = "arialbd.ttf" if bold else "arial.ttf"
    for cand in (Path(r"C:\Windows\Fonts") / name, Path(r"C:\Windows\Fonts\arial.ttf")):
        if cand.exists():
            return ImageFont.truetype(str(cand), size)
    return ImageFont.load_default()


def compose(index, shot, heading, caption):
    img = Image.new("RGB", (W, H), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    if shot is None:
        draw.text((W // 2, 250), "\n".join(textwrap.wrap(heading, 42)),
                  fill="white", font=font(44, True), anchor="mm", align="center")
        draw.text((W // 2, 430), caption, fill=(148, 163, 184),
                  font=font(24), anchor="mm")
        scene = img
    else:
        src = Image.open(SHOTS / shot).convert("RGB")
        box_w, box_h = W - 80, H - 210
        src.thumbnail((box_w, box_h))
        x = (W - src.width) // 2
        y = 95 + (box_h - src.height) // 2
        img.paste(src, (x, y))
        draw.rounded_rectangle([x - 3, y - 3, x + src.width + 3, y + src.height + 3],
                               radius=10, outline=(71, 85, 105), width=2)
        draw.text((40, 48), heading, fill="white", font=font(34, True))
        draw.rounded_rectangle([0, H - 92, W, H], radius=0, fill=(30, 41, 59))
        lines = textwrap.wrap(caption, 95)[:2]
        draw.text((W // 2, H - 46), "\n".join(lines), fill=(226, 232, 240),
                  font=font(23), anchor="mm", align="center")
        scene = img
    path = SCENES / f"scene_{index:02d}.png"
    scene.save(path)
    return path


async def tts(text, path):
    communicate = edge_tts.Communicate(text, VOICE, rate="+2%")
    await communicate.save(str(path))


def run(cmd):
    print("+", " ".join(cmd[:3]), "...")
    subprocess.run(cmd, check=True, capture_output=True)


def main():
    segments = []
    for i, (shot, heading, caption, narration) in enumerate(SCENE_LIST, 1):
        img = compose(i, shot, heading, caption)
        mp3 = AUDIO / f"scene_{i:02d}.mp3"
        asyncio.run(tts(narration, mp3))
        seg = WORK / f"seg_{i:02d}.mp4"
        run([FFMPEG, "-y", "-loop", "1", "-i", str(img), "-i", str(mp3),
             "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-vf", "scale=1280:720,fps=25", "-c:a", "aac", "-b:a", "128k", str(seg)])
        segments.append(seg)

    concat_list = WORK / "concat.txt"
    concat_list.write_text(
        "".join(f"file '{seg.as_posix()}'\n" for seg in segments), encoding="utf-8")
    final = OUT / "Demo_Video.mp4"
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c", "copy", str(final)])
    print(f"saved {final} ({final.stat().st_size/1024/1024:.1f} MB)")


if __name__ == "__main__":
    main()

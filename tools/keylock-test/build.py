"""Fetch the three stretchers at fixed commits and build ./.work/keylock.

Needs git and a C++ compiler (on a Mac: `xcode-select --install`).
Nothing is installed outside .work/, and nothing is fetched twice.
"""
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / ".work"
SRC = WORK / "src"
BINARY = WORK / "keylock"

REPOS = {
    "signalsmith-stretch": ("Signalsmith-Audio/signalsmith-stretch", "88061fd4eda56a2353c5d65c74aa3f4ccf76f9da"),
    "signalsmith-linear": ("Signalsmith-Audio/linear", "7bb1c8f36794d6980080ce817c91f8da8fe56a66"),
    "rubberband": ("breakfastquay/rubberband", "4b373f4502b64ce33aaceb7a6b1fe6283e070715"),
    "bungee": ("bungee-audio-stretch/bungee", "f52feafedd8e7423982daba1a9a48f7ddfd76f85"),
    "eigen": ("eigenteam/eigen-git-mirror", "c29c800126982c561e8d0b9255dc65474cd98de3"),
    "pffft": ("bungee-audio-stretch/pffft", "02fe7715a5bf8bfd914681c53429600f94e0f536"),
}


def run(*argv, cwd=None):
    p = subprocess.run([str(a) for a in argv], cwd=cwd, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"{' '.join(map(str, argv[:4]))} ... failed:\n{p.stderr[-2000:]}")


def fetch(name):
    repo, commit = REPOS[name]
    d = SRC / name
    if (d / ".fetched").exists() and (d / ".fetched").read_text() == commit:
        return
    d.mkdir(parents=True, exist_ok=True)
    run("git", "init", "-q", cwd=d)
    run("git", "fetch", "-q", "--depth", "1", f"https://github.com/{repo}", commit, cwd=d)
    run("git", "checkout", "-q", "-f", "FETCH_HEAD", cwd=d)
    (d / ".fetched").write_text(commit)


def build(say=print):
    ours = HERE / "keylock.cpp"
    newest = max(ours.stat().st_mtime, Path(__file__).stat().st_mtime)
    if BINARY.exists() and BINARY.stat().st_mtime > newest:
        return BINARY
    say("Fetching and building the three stretchers (once, a minute or two) ...")
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, REPOS))

    bungee, obj = SRC / "bungee", WORK / "obj"
    obj.mkdir(exist_ok=True)
    cxx, cc = os.environ.get("CXX", "c++"), os.environ.get("CC", "cc")
    bungee_flags = ["-std=c++20", "-O3", "-fwrapv", "-DNDEBUG", "-w", f"-I{SRC/'eigen'}", f"-I{SRC/'pffft'}",
                    f"-I{bungee}", "-DBUNGEE_VISIBILITY=", "-DBUNGEE_SELF_TEST=0",
                    "-Deigen_assert=BUNGEE_ASSERT1", "-DEIGEN_DONT_PARALLELIZE=1", '-DBUNGEE_VERSION="0"']
    jobs = [[cxx, *bungee_flags, "-c", f] for f in sorted((bungee / "src").glob("*.cpp"))]
    jobs += [[cc, "-O3", "-ffast-math", "-fno-finite-math-only", "-w", "-c", SRC / "pffft" / f]
             for f in ("pffft.c", "fftpack.c")]
    jobs.append([cxx, "-std=c++17", "-O3", "-DNDEBUG", "-w", "-c", SRC / "rubberband/single/RubberBandSingle.cpp"])
    jobs.append([cxx, "-std=c++20", "-O3", "-w", f"-I{SRC/'signalsmith-stretch'}", f"-I{SRC/'signalsmith-linear/include'}",
                 f"-I{SRC/'rubberband'}", f"-I{bungee}", "-c", ours])
    outs = [obj / (Path(j[-1]).stem + ".o") for j in jobs]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(lambda jo: run(*jo[0], "-o", jo[1]), zip(jobs, outs)))
    link = ["-framework", "Accelerate"] if os.uname().sysname == "Darwin" else ["-lpthread"]
    run(cxx, *outs, "-o", BINARY, *link)
    return BINARY


if __name__ == "__main__":
    print(build())

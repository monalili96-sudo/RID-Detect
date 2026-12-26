# Fix xtensa-esp32s3-elf-ld.exe failing on Windows non-ASCII project paths (e.g. D:\新款RID\...)
# when Arduino-ESP32 passes an absolute path to -Wl,-Map="<BUILD_DIR>/firmware.map".
import os

Import("env")

flags = env.get("LINKFLAGS", [])
new_flags = []
for f in flags:
    if isinstance(f, str) and f.startswith("-Wl,-Map="):
        rel_dir = os.path.relpath(env.subst("$BUILD_DIR"), env.subst("$PROJECT_DIR"))
        rel_map = os.path.join(rel_dir, env.subst("${PROGNAME}.map")).replace("\\", "/")
        new_flags.append('-Wl,-Map="%s"' % rel_map)
    else:
        new_flags.append(f)
env.Replace(LINKFLAGS=new_flags)

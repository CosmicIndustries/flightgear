#!/usr/bin/env python3
"""make-sky-overlay.py [FG_ROOT] [OUT]: write fgfs-mga's sky overlay (a FlightGear --data folder, which
FlightGear searches before FG_ROOT) from this FlightGear data's own ALS shaders. Defaults:
~/.fgfs/fgdata_2024_1 and ~/.local/share/fgfs-mga/sky-overlay. fgfs-mga passes --data only while
OUT/fgdata-version matches FG_ROOT/version (--no-sky or SKY=0 in the config leaves it out). Two edits, each anchored on the 2024.1 text (fails loudly if FlightGear changes):
 - Shaders/hazes.frag fog_func: above 6 km, thin the haze by the mean air density of the column below
   the eye (scale height 8.5 km), so the ground under a high jet isn't veiled white.
 - Effects/moon.eff + Shaders/mga-moon.*: the moon lit by the sun's direction (it was dim grey at night).
 - Shaders/skydome-ALS.frag aurora: 3.5x brighter so it can be seen on a small screen (same place and colour).
 - Effects/stars.eff: stars drawn as 2-pixel points so they can be seen on a small screen.
 - Shaders/skydome-ALS.frag: from above the haze layer, the ground past the drawn terrain shows through
   the haze (aerial perspective, clearer looking down, hazier toward the horizon) instead of one flat
   haze colour, with the same thin-air scaling. GPL-2.0-or-later, like the FlightGear shaders."""
import os, sys, pathlib, tempfile
home = pathlib.Path.home()
root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else home / ".fgfs/fgdata_2024_1"
out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else home / ".local/share/fgfs-mga/sky-overlay"
COLUMN = ("8500.0/alt * (1.0 - exp(-alt/8500.0)) / 0.7174")   # 1.0 at 6 km, 0.45 at 24 km (80,000 ft)
EDITS = {
 "Shaders/hazes.frag": [(
  "float fog_func (in float targ, in float alt)\n{\n  float fade_mix;\n",
  "float fog_func (in float targ, in float alt)\n{\n  float fade_mix;\n\n"
  "  // fgfs-mga sky: above 6 km the air below the eye is thinner than the visibility setting assumes;\n"
  "  // scale the optical depth by the column's mean density (scale height 8.5 km), floor 0.3.\n"
  "  if (alt > 6000.0) {targ *= max(" + COLUMN + ", 0.3);}\n")],
 "Effects/moon.eff": [(
  "  <!-- Fixed-pipeline fallback -->\n",
  "  <!-- fgfs-mga sky: the moon lit as the real moon is. The fixed pipeline lit it with the scene's\n"
  "       sun light, which FlightGear darkens at night, so the full moon came out dim grey. This\n"
  "       shades it by the sun's direction alone (Lommel-Seeliger, so the full moon stays bright\n"
  "       to its edge) and keeps FlightGear's reddening near the horizon. Surface colour comes from\n"
  "       FlightGear's own moon_color.png (a measured lunar albedo map, same layout as moon.png, which\n"
  "       has shading baked in and made the moon too dark). -->\n"
  "  <technique n=\"10\">\n"
  "    <pass>\n"
  "      <program>\n"
  "        <vertex-shader>Shaders/mga-moon.vert</vertex-shader>\n"
  "        <fragment-shader>Shaders/mga-moon.frag</fragment-shader>\n"
  "      </program>\n"
  "      <texture-unit><unit>1</unit><image>Textures/Sky/moon_color.png</image>\n"
  "        <filter>linear-mipmap-linear</filter><wrap-s>repeat</wrap-s><wrap-t>clamp</wrap-t></texture-unit>\n"
  "      <uniform><name>moonTex</name><type>sampler-2d</type><value type=\"int\">0</value></uniform>\n"
  "      <uniform><name>moonColor</name><type>sampler-2d</type><value type=\"int\">1</value></uniform>\n"
  "    </pass>\n"
  "  </technique>\n\n"
  "  <!-- Fixed-pipeline fallback -->\n")],
 "Effects/stars.eff": [(
  "    <pass>\n",
  "    <pass>\n"
  "      <!-- fgfs-mga sky: stars as 2-pixel points. A real star is a point, but one dim pixel on a\n"
  "           1280x720 screen (about 3 arcminutes) cannot show how bright it is, so most stars were\n"
  "           lost; no distance attenuation (the star sphere sits 80 km out). -->\n"
  "      <point>\n"
  "        <size>2.0</size>\n"
  "        <min-size>1.0</min-size>\n"
  "        <max-size>4.0</max-size>\n"
  "        <attenuation><x>1.0</x><y>0.0</y><z>0.0</z></attenuation>\n"
  "      </point>\n")],
 "Shaders/skydome-ALS.frag": [(
  "// blur the upper skydome edge when we're outside the atmosphere\n",
  "// fgfs-mga sky: from above the haze layer the ground past the drawn terrain shows through the haze\n"
  "// (aerial perspective) instead of one flat haze colour, with the same thin-air scaling as hazes.frag.\n"
  "if (delta_z < 0.0)\n"
  "\t{\n"
  "\tfloat mgaBelow = 1.0 - smoothstep(ctterrain - 0.004, ctterrain + 0.001, ct);\n"
  "\tif (mgaBelow > 0.0)\n"
  "\t\t{\n"
  "\t\tfloat mgaS = 1.0;\n"
  "\t\tif (alt > 6000.0) {mgaS = max(" + COLUMN + ", 0.3);}\n"
  "\t\tfloat mgaCt = max(-ct, 0.02);\n"
  "\t\tfloat mgaT = exp(-mgaS * (min(lAltitude/mgaCt, 25000.0)/vis + alt/avisibility/mgaCt));\n"
  "\t\t// grazing lines of sight near the horizon cross hundreds of km of the haze layer: fade to haze there\n"
  "\t\tmgaT *= smoothstep(ctterrain, ctterrain - 0.08, ct);\n"
  "\t\tvec3 mgaGround = vec3(0.135, 0.17, 0.185) * 1.8 * hazeColor * earthShade;\n"
  "\t\tcolor = mix(color, mix(color, mgaGround, mgaT), mgaBelow);\n"
  "\t\t}\n"
  "\t}\n\n"
  "// blur the upper skydome edge when we're outside the atmosphere\n"),
 ("  color.rgb += auroraBaseColor * aurora_v * aurora_h * aurora_fade_in * aurora_visible_strength * aurora_strength;\n",
  "  // fgfs-mga sky: like the stars, the aurora as drawn (green at most 0.2) is far dimmer on a small\n"
  "  // screen than a real display looks to dark-adapted eyes; same place, shape and colour, 3.5x brighter.\n"
  "  color.rgb += 3.5 * auroraBaseColor * aurora_v * aurora_h * aurora_fade_in * aurora_visible_strength * aurora_strength;\n"),
 ("uniform float aurora_strength;\n",
  "uniform float aurora_strength;\n"
  "uniform float mga_aurora_dirx;   // fgfs-mga sky: toward the magnetic pole, in the dome's frame (mga-aurora.nas)\n"
  "uniform float mga_aurora_diry;\n"),
 ("  vec3 direction = vec3 (1.0, 0.0, 0.0);\n",
  "  // fgfs-mga sky: the dome's x axis points at the sun's azimuth, so (1,0,0) put the aurora under the sun.\n"
  "  vec3 direction = vec3 (mga_aurora_dirx, mga_aurora_diry, 0.0);\n"
  "  if (dot(direction, direction) < 0.25) {direction = vec3 (1.0, 0.0, 0.0);}\n")],
}
NEW = {   # whole new files, fgfs-mga's own (GPL-2.0-or-later)
 "Shaders/mga-moon.vert": """#version 120
// fgfs-mga sky: moon, see Effects/moon.eff
varying vec3 vN;
varying vec3 vP;
void main()
{
  vec4 ep = gl_ModelViewMatrix * gl_Vertex;
  vP = ep.xyz;
  vN = gl_NormalMatrix * gl_Normal;
  gl_TexCoord[0] = gl_MultiTexCoord0;
  gl_Position = ftransform();
}
""",
 "Shaders/mga-moon.frag": """#version 120
// fgfs-mga sky: moon lit by the sun's direction only. Lommel-Seeliger: brightness ~ mu0/(mu0+mu),
// scaled so the full moon is 1.0; the moon has almost no limb darkening, and a thin crescent is bright.
uniform sampler2D moonTex;    // moon.png: used only for its alpha
uniform sampler2D moonColor;  // moon_color.png: albedo
varying vec3 vN;
varying vec3 vP;
void main()
{
  vec4 lp = gl_LightSource[0].position;
  vec3 L = normalize(lp.w == 0.0 ? lp.xyz : lp.xyz - vP);
  vec3 N = normalize(vN);
  vec3 V = normalize(-vP);
  float mu0 = max(dot(N, L), 0.0);
  float mu = max(dot(N, V), 0.001);
  float b = min(2.0 * mu0 / (mu0 + mu), 1.5);
  vec4 tex = texture2D(moonTex, gl_TexCoord[0].st);
  vec3 albedo = texture2D(moonColor, gl_TexCoord[0].st).rgb;
  vec4 tint = gl_FrontMaterial.diffuse;   // FlightGear's horizon reddening (SGMoon::repaint)
  gl_FragColor = vec4(albedo * tint.rgb * b, tex.a * tint.a);
}
""",
}
def atomic_write(path, data):
    """Replace one generated overlay file atomically; never follow an existing symlink."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".new-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def skydome_eff(text):
    """Bind the two aurora-direction uniforms in Effects/skydome.eff (every technique that has aurora_strength)."""
    par = "<aurora_strength><use>/environment/aurora/strength</use></aurora_strength>"
    if text.count(par) != 1:
        sys.exit("Effects/skydome.eff: anchor found %d times; not writing the overlay" % text.count(par))
    text = text.replace(par, par + "\n    <mga_aurora_dirx><use>/environment/aurora/mga-dir-x</use></mga_aurora_dirx>"
                                 "\n    <mga_aurora_diry><use>/environment/aurora/mga-dir-y</use></mga_aurora_diry>")
    block = "".join("<uniform>\n        <name>mga_aurora_dir%s</name>\n        <type>float</type>\n"
                    "        <value><use>mga_aurora_dir%s</use></value>\n      </uniform>\n      " % (ax, ax) for ax in "xy")
    starts, j = [], text.find("<name>aurora_strength</name>")
    while j >= 0:
        u = text.rfind("<uniform>", 0, j)
        if u < 0:
            sys.exit("Effects/skydome.eff: uniform block not found; not writing the overlay")
        starts.append(u)
        j = text.find("<name>aurora_strength</name>", j + 1)
    if not starts:
        sys.exit("Effects/skydome.eff: no aurora uniform; not writing the overlay")
    for u in reversed(starts):
        text = text[:u] + block + text[u:]
    return text
texts = {}
for rel, edits in EDITS.items():
    text = (root / rel).read_text()
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            sys.exit(f"{rel}: anchor found {n} times, FlightGear changed this shader; not writing the overlay")
        text = text.replace(old, new)
    texts[rel] = text
texts["Effects/skydome.eff"] = skydome_eff((root / "Effects/skydome.eff").read_text())
texts.update(NEW)
for extra in ("space-weather.py", "mga-aurora.nas"):   # live aurora, run by fgfs-mga (LIVE_SKY)
    src = pathlib.Path(__file__).resolve().parent / extra
    if src.exists():
        texts[extra] = src.read_text()
# Invalidate an older version marker before the first output write. If interrupted,
# fgfs-mga will not pass this incomplete overlay to FlightGear as current.
out.mkdir(parents=True, exist_ok=True)
version_marker = out / "fgdata-version"
if version_marker.exists() or version_marker.is_symlink():
    version_marker.unlink()

for rel, text in texts.items():          # write only once every anchor matched
    dst = out / rel
    atomic_write(dst, text)
    print("wrote", dst)
# Sky textures: link FlightGear's own, so a FlightGear built with the fgfs-mga sun patch can take the whole set
# from here; space-weather.py then swaps sun.png for one made from today's NASA SDO image.
sky = out / "Textures/Sky"
sky.mkdir(parents=True, exist_ok=True)
for f in sorted((root / "Textures/Sky").iterdir()):
    d = sky / f.name
    if d.exists() and not d.is_symlink():      # a live sun already made: keep it
        continue
    if d.is_symlink():
        d.unlink()
    d.symlink_to(f)
atomic_write(version_marker, (root / "version").read_text())

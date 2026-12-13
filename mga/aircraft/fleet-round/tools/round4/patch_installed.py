#!/usr/bin/env python3
"""patch_installed.py AIRCRAFT_DIR: hooks round 4's spray effects and Air Tractor menu into an installed
Cosmic-AT502B or Cosmic-AT802. Safe to run twice: each change is skipped when it is already there."""
import glob, os, sys

d = os.path.abspath(sys.argv[1])
folder = os.path.basename(d)
setf = glob.glob(os.path.join(d, "*-set.xml"))[0]
model = os.path.join(d, "Models", folder + ".xml")

s = open(model).read()
if "spray-fx.xml" not in s:
    s = s.replace("</PropertyList>", """	<model>
		<name>SprayFX</name>
		<path>Aircraft/%s/Models/spray-fx.xml</path>
	</model>
</PropertyList>""" % folder)
    open(model, "w").write(s)
    print(folder, "model: spray effects added")

s = open(setf).read()
if "cosmic_ag.fill" not in s:
    def item(label, script):
        return """
						<item>
							<label>%s</label>
							<binding><command>nasal</command><script>%s</script></binding>
						</item>""" % (label, script)
    menu = """		<menubar>
			<default>
				<menu n="100">
					<label>Air Tractor</label>
					<enabled type="bool">true</enabled>%s%s%s%s%s
				</menu>
			</default>
		</menubar>
	</sim>""" % (item("Load hopper (on the ground)", "cosmic_ag.fill()"),
                 item("Rate up 0.5 gal/acre", "cosmic_ag.rate(0.5)"),
                 item("Rate down 0.5 gal/acre", "cosmic_ag.rate(-0.5)"),
                 item("Clear the A-B line", "cosmic_ag.reset_ab()"),
                 item("Boom on/off", "setprop('/controls/ag/spray', !getprop('/controls/ag/spray'))"))
    s = s.replace("\t</sim>", menu, 1)
    open(setf, "w").write(s)
    print(folder, "set file: Air Tractor menu added")

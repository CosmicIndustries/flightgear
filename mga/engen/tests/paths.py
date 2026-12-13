"""Shared paths for the EnGen tests: where the code, the repo's cruise clip and the outputs are."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ENGEN = os.path.dirname(HERE)
REPO = os.path.dirname(ENGEN)
sys.path.insert(0, ENGEN)

# the real recording the tests calibrate against (Cessna 172S, IO-360, labelled 2250 rpm)
CRUISE_WAV = os.path.join(REPO, "aircraft", "real-sounds", "Sounds", "piston-cruise.wav")
# outputs go to $ENGEN_OUT, or a temp folder; nothing is written inside the repo
OUT = os.environ.get("ENGEN_OUT") or os.path.join(tempfile.gettempdir(), "engen-test-out")
os.makedirs(OUT, exist_ok=True)
GENOME = os.path.join(OUT, "piston-cruise.json")


def cruise_genome():
    """Run the analyzer on the repo's cruise clip once and return the genome JSON path."""
    if not os.path.exists(GENOME) or os.path.getmtime(GENOME) < os.path.getmtime(CRUISE_WAV):
        import engine_analyze as ea
        ea.analyze(CRUISE_WAV, 4, 500.0, 3000.0, (40.0, 2000.0), OUT)
    return GENOME

"""Every machine location the pipeline touches, in one place."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The folder holding the game, the server and the reference trees (outside the repository).
WORKSPACE = os.environ.get("ATHERION_WORKSPACE", r"D:\atherion-work")
WORK = os.path.join(ROOT, "work")
OUT = os.path.join(ROOT, "out")

GAME = os.environ.get("ATHERION_GAME", r"E:\Bronzebeard\work\coa64-testclient")
GAME_DATA = os.path.join(GAME, "Data")
SERVER = os.path.join(WORKSPACE, "server")
CORE = os.environ.get("ATHERION_CORE", r"E:\Bronzebeard\repo\core\azerothcore-wotlk-coa")

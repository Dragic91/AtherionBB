"""What kind of thing a model is, by its path: a tree, a bush, a fence. One test for the measure (world_mix.py) and the choice (world_palette.py), old files and modern ones alike. A name is all the data says: `other` is what no word names, and it is counted, not hidden."""
import re

# the first that matches: a stump before a tree, a wood pile before a log, a stone lantern before a stone
_ORDER = (
    ("other", r"volumetric|lightshaft|lightbeam|waterfall|hanging_?moss|treehut|bedcanopy|canopybed|minecar|pulley"),
    ("underwater", r"seaweed|seaplant|starfish|coral|kelp|anemone|underwater|barnacle|clam"),
    ("critter", r"butterfl|firefl|bird\d|seagull|fish\d|fishskel"),
    ("lamp", r"lamp|lantern|torch|brazier|candle|sconce|streetlight|lightpost|firepit|campfire|bonfire|candelabra"),
    ("sign", r"signpost|sign\d|_sign|sign_|roadsign|billboard|plaque"),
    ("cart", r"^cart|_cart|cart\d|wagon|wheelbarrow|carriage|^wheel|_wheel"),
    # a building's kin: a wall, a ruin, a pillar. They stand as buildings stand: same shape only (WORLD_ART.md)
    ("structure", r"wall|ruin|pillar|column|bridge|dock|pier|statue|outpost|^hut|_hut|hut\d|scaffold|tent|tower|arch\d|_arch|dome|plaza|stair|monument|obelisk|battlement|gazebo|portal|altar"),
    ("fence", r"fence|railing|palisade|^gate|_gate|gate\d|picket|^wall\d|_wall|stonewall|trellis|barricade|hedgewall|bollard|woodpost"),
    ("stump", r"stump|^log\d|_log|logs\d|elwynnlog|fallen|deadlog|treetrunk|driftwood|lumber"),
    ("tree", r"tree|canopy\d|^pine|_pine|pine\d|palm|willow|^oak|_oak|birch|maple|spruce|cedar|sapling|aspen|sequoia|^fir\d|baobab|acacia|cypress"),
    ("flower", r"flower|lily|lilies|poppy|blossom|petal|mushroom|fungus|toadstool|bloom|lotus|daisy|rose\d"),
    ("grass", r"grass|^reed|_reed|cattail|^weed|_weed|wheat|cornstalk|^corn\d|_crop|pumpkin"),
    ("bush", r"bush|shrub|fern|hedge|^vine|_vine|vine\d|ivy|bramble|plant|thorn|^root|_root|roots\d|moss|cactus|aloe|succulent|foliage|undergrowth|sprout|leaf|leaves|branch"),
    ("rock", r"rock|boulder|^stone\d|^stones|_stone|stones\d|cliff|crag|pebble|mesa|outcrop|spire\d|^ore\d|crystal|geode"),
    ("prop", r"barrel|crate|sack|^jar|_jar|jar\d|jug|urn\d|vase|bucket|haystack|hay|^well\d|_well|anvil|table|chair|bench|stool|grave|tomb|basket|box\d|^pot\d|_pot|pot\d|cauldron|ladder|trough|pail|^keg|_keg|keg\d|bone|skull|skeleton|spine"),
)
_TESTS = [(k, re.compile(rx)) for k, rx in _ORDER]
# a folder says a kind only by what it is wholly: `...\trees\kalidar01`, not the `thorn` of `stranglethorn`
_FOLDERS = ((r"(lights|lanterns|lamps?|lampposts?)$", "lamp"), (r"(trees?)$", "tree"), (r"(bush|bushes|plants|shrubs)$", "bush"), (r"(rocks?|boulders?)$", "rock"), (r"(flowers|mushrooms?)$", "flower"), (r"fences?$", "fence"), (r"(crates?|barrels?|barrelsandcrates|containers|furniture)$", "prop"), (r"signs$", "sign"))
KINDS = tuple(k for k, _ in _ORDER if k != "other") + ("other",)
# what the owner names: the kinds the proof holds a zone to
LOOK_KINDS = ("tree", "stump", "bush", "grass", "flower", "rock", "fence", "lamp", "sign", "cart", "prop")


def kind_of(path):
    p = path.lower().replace("/", "\\")
    parts = p.split("\\")
    leaf = parts[-1].rsplit(".", 1)[0]
    for k, rx in _TESTS:
        if rx.search(leaf):
            return k
    for part in parts[-2:0:-1]:
        for rx, k in _FOLDERS:
            if re.search(rx, part):
                return k
    return "other"

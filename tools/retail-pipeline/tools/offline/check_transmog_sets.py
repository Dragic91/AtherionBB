"""The Sets tab's class, race and faction rule over every row of retail's TransmogSet against the game's catalogue, each mutation of the rule failing; the Transmog micro button's art against the row's."""
import transmog_sets_walk as walk


def run(result, shared):
    faults, counts = walk.walk(say=result.note)
    for row in faults:
        result.fault(row)
    if not counts:
        result.fault("the walk read nothing")
    for name in walk.MUTATIONS:
        caught, _ = walk.walk(name, say=lambda *_: None)
        if not caught:
            result.fault("the mutation %s passes the walk: it is blind" % name)
        else:
            result.note("mutation %s: %d faults" % (name, len(caught)))
    faults, _ = walk.art_walk(say=result.note)
    for row in faults:
        result.fault(row)
    old, _ = walk.art_walk((30.3, -1.9, 0.7), say=lambda *_: None)
    if not old:
        result.fault("the Transmog button's numbers before the fix pass the art check: it is blind")
    result.not_covered.append("What the client lists: Parity/proofs/Z_transmog_sets.py reads each class's list against this walk. A condition's quests, modifier trees and covenants are not asked.")

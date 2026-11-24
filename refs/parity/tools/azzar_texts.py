"""Azzar Faire restoration, quest completion texts.

  python3 azzar_texts.py <out sql>

38 live Faire quests have no completion text in any source: the client quest cache does not hold it (it comes with
SMSG_QUESTGIVER_OFFER_REWARD), the package has 25 and no archive, database site or video found has the others. These
are written for the Faire (INFERRED), in the voice of each quest's own NPC as its live quest text shows it; each daily
repeats its first-time quest's text.
"""
import sys

TALK, CHEER, BOW, LAUGH, NOD = 1, 4, 2, 11, 273

TEXTS = {
    1650206: (LAUGH, "Ahhh, dat be da smell! Da Sleeper's mushrooms, fresh from da temple.$B$B<Kamamaw sniffs the bundle "
                     "and his eyes roll back for a moment.>$B$BDem Noggenfogger fools can keep dey notebooks. Here, mon, "
                     "take dis for ya trouble. And if ya ever feel like seein' da stars in da daytime... ya know where to "
                     "find me."),
    1650207: (LAUGH, "Seven of them? Ha! The island already sounds quieter.$B$B<Finner wipes the remains off the counter with "
                     "a rag, grinning.>$B$BDon't tell the bleeding hearts, but you did this place a favor. Here, your "
                     "pay. Come back when the next batch hatches, they always do."),
    1650208: (BOW, "Bananas! Oh, you found the sweet ones.$B$B<Nohana cradles the fruit as if it were one of her chicks.>$B$B"
                   "My little wonkas will eat well tonight, and the ones out there know a friend when they see one now. "
                   "Thank you, $N. Take this, and keep an eye on that hunter for me."),
    1650209: (CHEER, "Look at dat pile! Da faire be shinin' brighter already, mon.$B$B<Swipz tips the scraps into his cart "
                     "with practiced care.>$B$BDa goblins call it trash, I call it job security. Here be ya tickets, "
                     "fresh from da same pot dey pay me from."),
    1650210: (TALK, "Da roaches squashed and da flies coughin' on poison? Ya did good, mon.$B$B<Swipz takes a deep breath "
                    "and immediately regrets it.>$B$BStill smells like a troll's sock out dere, but at least it ain't "
                    "crawlin' toward da faire no more. Take dis. Ya earned it twice."),
    1650211: (TALK, "Shh, not so loud. Let me see.$B$B<Lyswy holds a shard up to the light and smiles.>$B$BWiltedsong glass, "
                    "clean breaks, no questions. You have a gift for this, friend. Here's your cut. And remember: you "
                    "never met me."),
    1650212: (BOW, "The ruins can breathe again. I can almost feel it.$B$B<Wixie closes her eyes and kneels by the "
                   "seedlings.>$B$BMy mentor would have been proud of you. The island remembers those who heal it, $N. "
                   "Please, take this, and come back whenever the corruption creeps in again."),
    1650214: (CHEER, "Big plant head! You kill it. Good, very good.$B$B<Nats pokes the head with his baton, just to be "
                     "sure.>$B$BSecurity team say impossible. Security team wrong. You get reward, and you get Nats' "
                     "respect. Second one more rare."),
    1650215: (NOD, "Mosslings gone? Swamp quiet now. Customers happy, Nats happy.$B$B<Nats makes a mark on his clipboard.>"
                   "$B$BYou good at this. Maybe you work security one day. For now, take reward."),
    1650216: (TALK, "Erky's safe? Really?$B$B<Miki throws his arms around your waist, then quickly lets go and looks "
                    "around.>$B$BThank you, thank you! You won't tell my dad, right? Here, this is everything I won at the "
                    "games. It's yours. A hero should have tickets too."),
    1650217: (CHEER, "My ring! You found my ring!$B$B<Murfe slips it on with trembling hands and takes a long, relieved "
                     "sip.>$B$BMy wife would have... no, let's not think about what she would have done. Thank you, "
                     "friend. Now, has anyone seen my son?"),
    1650218: (CHEER, "Now that is a haul! Forty-eight pieces of the island's finest crab.$B$B<Gobish is already sliding the "
                     "meat onto skewers.>$B$BThe line will be around the tent by sundown. As promised: your reward, and "
                     "one crab skewer, hot off the grill. Careful, it bites back."),
    1650219: (CHEER, "Bravo! Did you hear the crowd? That's the sound of real teamwork.$B$B<Labley catches the last torch and "
                     "bows deeply.>$B$BMagic, fire and a few brave friends. That's the whole secret of the show. Take "
                     "this, and keep the spark."),
    1650220: (TALK, "Da best beer of da faire, and ya brought it to me without a drop spilled. Da spirits like dat.$B$B"
                    "<Mojojuju takes a slow sip and stares into the foam.>$B$BYes... da future be stirrin'. Sit, $N. "
                    "Da readin' be only beginnin'."),
    1650221: (TALK, "Da cards have spoken, and dey ain't shy about it.$B$B<Mojojuju taps the last card with a long "
                    "fingernail.>$B$BDa Tower, da Wheel, and a stranger from across da sea. Ya path be twisted, but it "
                    "be yours. Remember what ya heard, and take dis for da road."),
    1650222: (TALK, "Three bones, three ages. Old troll, cursed vrykul, and someone who should have stayed at da faire.$B$B"
                    "<Mojojuju casts the bones on the mat. They settle in a near-perfect circle.>$B$BDat be rare, mon. "
                    "Da bones say ya will see what lies beneath dis island. Whether ya like it... dey don't say."),
    1650223: (TALK, "You walked where the trolls once prayed, and you saw how their glory decayed.$B$B<Amadeus' voice drops, "
                    "the rhyme gone.>$B$BThe tower, the crypt, the burial ground. They all point to the same place, and "
                    "the same mistake. Take this. You will need your strength for what comes next."),
    1650224: (TALK, "The tablet speaks, though the stone is old; the trolls' last words are finally told.$B$B<Amadeus runs "
                    "a translucent hand over the carvings and falls silent.>$B$BThey did not fall to war or famine. They "
                    "woke something, and it answered. Thank you, $N. Few would have gone so deep."),
    1650225: (TALK, "These samples... yes. His consciousness is still in the soil, right beneath the faire's feet.$B$B"
                    "<The projection flickers as Amadeus studies the samples.>$B$BGizmo built his marvel on a grave and "
                    "calls it a foundation. I will need time with these. Take this for your help."),
    1650226: (CHEER, "You played it! So? Tell me everything!$B$B<Gizmo leans so close his goggles nearly touch your nose.>"
                     "$B$BThe lights, the entities, the random arenas... magnificent, isn't it? Zikk and Mizzle outdid "
                     "themselves, and so did you. Here, a little thank-you from the management!"),
    1650236: (BOW, "You gave them all a bottle? Every single one?$B$B<Selma clasps her hands, eyes shining.>$B$BOh, I can "
                   "sleep tonight knowing they won't faint up there. You have a kind heart, $N. Please, take this."),
    1650237: (TALK, "The abomination is no more. Yth'qwa's servant lies broken in the dark.$B$B<Amadeus is quiet for a "
                    "long while.>$B$BGizmo will not thank you, because Gizmo will never know. But the island is a little "
                    "safer tonight, and that is enough. Take this, $N."),
    1650265: (CHEER, "You did it! You faced the A.B.Y.S.S. and came out the other side!$B$B<Mizzle bounces on his heels.>"
                     "$B$BRandom entity, random map, random everything, and you still made it! Told you, no better way to "
                     "explain it. Here's your reward. Same time tomorrow?"),
}
DAILIES = {1650250: 1650206, 1650251: 1650207, 1650252: 1650208, 1650253: 1650209, 1650254: 1650210, 1650255: 1650211,
           1650256: 1650212, 1650258: 1650214, 1650259: 1650215, 1650260: 1650216, 1650261: 1650217, 1650262: 1650218,
           1650263: 1650219, 1650264: 1650237, 1650274: 1650236}

PROGRESS = {
    1650206: "Ya got da mushrooms, mon? Da orbit don't wait forever.",
    1650207: "Still hearing those squeaks out there. Have you thinned them out yet?",
    1650208: "Did you find the sweet bananas? My little ones are hungry.",
    1650209: "Da trash don't pick itself up, mon. How's dat collectin' goin'?",
    1650211: "Keep your voice down. Got the shards?",
    1650212: "The ruins are still sick. Have you planted the seeds?",
    1650214: "Big plant still alive? Nats waiting for head.",
    1650217: "D-did you find it? My ring? Please tell me you found it...",
    1650218: "The grill is hot and the line is long! Got that crab meat?",
    1650220: "Da spirits be thirsty, $N. Where be dat beer?",
    1650222: "Three bones, mon. Old, cursed and new. Da future don't read itself.",
    1650225: "The samples, $N. His mind lies in that soil; I must know how deep.",
    1650238: "Got the goods? Quietly, please. The walls at this faire have ears, and most of them are goblin.",
}
REQUEST_DAILIES = {1650250: 1650206, 1650251: 1650207, 1650252: 1650208, 1650253: 1650209, 1650255: 1650211,
                   1650256: 1650212, 1650258: 1650214, 1650261: 1650217, 1650262: 1650218, 1650239: 1650238,
                   1650275: 1650238, 1650276: 1650238}
progress = dict(PROGRESS)
progress.update({d: PROGRESS[q] for d, q in REQUEST_DAILIES.items()})
rows = dict(TEXTS)
rows.update({d: TEXTS[q] for d, q in DAILIES.items()})
out = ["-- Azzar Faire restoration, quest completion texts (generated by refs/parity/tools/azzar_texts.py; do not edit by hand).",
       "-- No source holds them (the client quest cache has no offer text): written in each NPC's voice (INFERRED).",
       "DELETE FROM `quest_offer_reward` WHERE `ID` IN (%s);" % ", ".join(str(i) for i in sorted(rows)),
       "INSERT INTO `quest_offer_reward` (`ID`, `Emote1`, `Emote2`, `Emote3`, `Emote4`, `EmoteDelay1`, `EmoteDelay2`,",
       "`EmoteDelay3`, `EmoteDelay4`, `RewardText`, `VerifiedBuild`) VALUES"]
vals = []
for i in sorted(rows):
    emote, text = rows[i]
    vals.append("(%d, %d, 0, 0, 0, 0, 0, 0, 0, '%s', 0)" % (i, emote, text.replace("\\", "\\\\").replace("'", "\\'")))
out.append(",\n".join(vals) + ";")
out.append("-- Progress texts of the item quests (the 'Do you have them?' page), same source gap (INFERRED).")
out.append("DELETE FROM `quest_request_items` WHERE `ID` IN (%s);" % ", ".join(str(i) for i in sorted(progress)))
out.append("INSERT INTO `quest_request_items` (`ID`, `EmoteOnComplete`, `EmoteOnIncomplete`, `CompletionText`, `VerifiedBuild`) VALUES")
out.append(",\n".join("(%d, %d, %d, '%s', 0)" % (i, TALK, TALK, t.replace("'", "\\'")) for i, t in sorted(progress.items())) + ";")
open(sys.argv[1], "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("completion texts", len(rows))

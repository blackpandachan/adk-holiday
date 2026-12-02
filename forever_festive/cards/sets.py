"""Series 2: Creatures of the North Pole. The set list, like a real trading card set.

25 numbered creatures (6 per house plus the Mythic Midnight Puma) and 4 secret-rare bosses.
Each entry is fixed: name, house, rarity, rating (overall strength), ability and the portrait
brief used once to paint its base art. Base art ships in cards/assets/legends/<id>.jpg, so
opening a pack costs no images; only an Alt Art pull paints something new.
"""
from __future__ import annotations

SET_NAME = "Creatures of the North Pole"
SET_CODE = "S2"

# id, no, name, species, house, rarity, rating, ability, gear/portrait, flavour
_ROSTER = [
    # ---- Frost: cool heads, perfect aim (freeze and shield)
    ("pip", 1, "Pip", "Snowy Owlet", "Frost", "Common", 55, "freeze",
     "a round fluffy snowy owl chick in tiny aviator goggles and a knitted scarf, mid-flap over a frozen lake",
     "Too small to fly far, too stubborn to stop trying."),
    ("fjord", 2, "Fjord", "Arctic Fox", "Frost", "Common", 58, "gift_wrap",
     "a sleek white arctic fox in mirrored ski goggles and a silver racing bib, carving down a moonlit slope",
     "Wraps a present in the time it takes you to blink."),
    ("sable", 3, "Sable", "Ermine", "Frost", "Rare", 64, "freeze",
     "a tiny white ermine figure-skater in a sparkling ice-blue leotard, spinning on a frozen pond",
     "Her triple axel leaves frost patterns on the ice."),
    ("nils", 4, "Nils", "Narwhal", "Frost", "Rare", 67, "blizzard",
     "a narwhal in an ice-hockey helmet, its spiral tusk wrapped in tinsel, bursting up through sea ice",
     "Captain of the Arctic Ocean hockey league. Undefeated. Unbothered."),
    ("aurora", 5, "Aurora", "Snow Leopard", "Frost", "Epic", 74, "pounce",
     "a majestic snow leopard in a silver puffer vest and an ice crystal crown, leaping across glacier peaks under the northern lights",
     "Moves so quietly the snow forgets she was there."),
    ("glacius", 6, "Glacius", "Polar Bear", "Frost", "Legendary", 82, "blizzard",
     "an enormous polar bear in gleaming crystal-ice armour and a captain's armband, roaring on a frozen stadium pitch",
     "When Glacius sneezes, it snows for a week."),
    # ---- Ember: hot cocoa, hotter pace (big hits)
    ("cinder", 7, "Cinder", "Robin", "Ember", "Common", 54, "pounce",
     "a plump red-breasted robin in a tiny red racing jacket and goggles, zooming low over snowy rooftops",
     "First bird awake on Christmas morning, every year."),
    ("toasty", 8, "Toasty", "Red Panda", "Ember", "Common", 57, "hot_cocoa",
     "a red panda in a striped beanie clutching a steaming thermos of cocoa, skidding on a sled",
     "Carries emergency cocoa. Has never once shared it."),
    ("blitz", 9, "Blitz", "Reindeer", "Ember", "Rare", 65, "sleigh_dash",
     "a lean young reindeer sprinter in a red track suit and spiked hoof-shoes, exploding off the starting line on an icy track",
     "Training for the night that matters."),
    ("flicker", 10, "Flicker", "Phoenix Chick", "Ember", "Rare", 66, "rally",
     "a fluffy phoenix chick with glowing ember feathers and a tiny knitted hat, warming the snow around it",
     "Every time it hiccups, someone's mittens get toasty."),
    ("comet", 11, "Comet", "Flying Reindeer", "Ember", "Epic", 75, "blizzard",
     "a powerful flying reindeer in a red-and-gold harness with jet-sled thrusters, streaking across a starry sky trailing sparks",
     "Holds the record for the North Pole to Rio. Twice."),
    ("inferno", 12, "Inferno", "Yule Dragon", "Ember", "Legendary", 83, "avalanche",
     "a majestic crimson dragon in a giant knitted festive scarf, breathing warm golden sparks that melt the snow into steam",
     "Keeps the whole North Pole warm. Hates being called a heater."),
    # ---- Tinsel: all sparkle, all heart (heal and support)
    ("waddles", 13, "Waddles", "Penguin", "Tinsel", "Common", 55, "hot_cocoa",
     "a cheerful penguin in a red bow tie and a sequin waistcoat, belly-sliding across a glittering ice rink",
     "The life of every office party. Especially the ones on ice."),
    ("bauble", 14, "Bauble", "Hedgehog", "Tinsel", "Common", 57, "tinsel_trap",
     "a hedgehog with tiny shiny baubles hung on its quills, rolling through snow like a glittering snowball",
     "Please do not hug Bauble. Admire Bauble."),
    ("gilda", 15, "Gilda", "Swan", "Tinsel", "Rare", 63, "snow_angel",
     "an elegant white swan with tinsel-edged wings in a tutu, gliding across a frozen lake lined with fairy lights",
     "Her dance can melt a frozen heart, and a frozen pond."),
    ("marzipan", 16, "Marzipan", "Snow Hare", "Tinsel", "Rare", 67, "rally",
     "a white snow hare in a ribbon-trimmed cape and roller skates, mid-leap past a gingerbread house",
     "Hops so fast she delivers presents before you write the list."),
    ("velvet", 17, "Velvet", "Peacock", "Tinsel", "Epic", 73, "tinsel_trap",
     "a peacock in a velvet smoking jacket fanning a tail of shimmering glass ornaments in a snowy palace garden",
     "Every feather is a hand-blown ornament. Every one is fragile. So is his ego."),
    ("starla", 18, "Starla", "Celestial Stag", "Tinsel", "Legendary", 81, "snow_angel",
     "a majestic white stag whose antlers are woven with starlight and fairy lights, standing on a snowy hill under a galaxy",
     "Where she walks, the stars come down to look."),
    # ---- Evergreen: steady all season (big Cheer, hard to snow under)
    ("bramble", 19, "Bramble", "Badger", "Evergreen", "Common", 56, "gift_wrap",
     "a sturdy badger in a red buffalo-plaid jacket and a hard hat, hauling a fir tree through a snowy forest",
     "Has chopped, carried and decorated 4,000 trees. Still counting."),
    ("pinecone", 20, "Pinecone", "Red Squirrel", "Evergreen", "Common", 54, "sleigh_dash",
     "a red squirrel goalkeeper in oversized padded gloves diving to save a snowball in front of a pinecone goal",
     "Saves everything. Including acorns. Mostly acorns."),
    ("moss", 21, "Moss", "Musk Ox", "Evergreen", "Rare", 66, "gift_wrap",
     "a shaggy musk ox in a hi-vis vest and ear muffs, carrying a tower of wrapped parcels through a blizzard",
     "Has never once dropped a parcel. Has dropped several elves."),
    ("tundra", 22, "Tundra", "Grey Wolf", "Evergreen", "Rare", 64, "pounce",
     "a grey wolf in a snowboard jacket and goggles, carving a huge backside air over a pine forest",
     "Lone wolf on the slope. Pack animal at the cocoa bar."),
    ("yukon", 23, "Yukon", "Moose", "Evergreen", "Epic", 76, "avalanche",
     "a giant moose wearing a sled harness piled with decorated Christmas trees, charging through deep powder snow",
     "If Yukon is late, the trees are early."),
    ("juniper", 24, "Grand Juniper", "Woolly Mammoth", "Evergreen", "Legendary", 84, "snow_angel",
     "an ancient woolly mammoth draped in an evergreen garland harness with lanterns, tusks wound with ribbons, walking through a snow-filled valley",
     "Remembers every winter there has ever been. Liked this one best."),
    # ---- The mascot
    ("midnight", 25, "Midnight", "PUMA Black Cat", "Ember", "Mythic", 90, "pounce",
     "a sleek, powerful black puma mid-leap in a red-and-white racing kit and scarf, leaping across a snowy stadium roof under floodlights, majestic and fast",
     "The fastest cat in the North Pole. Nobody has ever seen it land."),
]

ABILITIES: dict[str, dict] = {
    "blizzard": {"name": "Blizzard", "text": "Throw x1.6 damage.", "short": "Big hit"},
    "freeze": {"name": "Deep Freeze", "text": "Throw x0.6 damage and the rival skips its next move.",
               "short": "Hit + skip"},
    "hot_cocoa": {"name": "Hot Cocoa", "text": "Heal 40% of this card's max Cheer.", "short": "Heal self"},
    "gift_wrap": {"name": "Gift Wrap", "text": "Goes first and blocks every snowball this turn.",
                  "short": "Block"},
    "rally": {"name": "Rally", "text": "Your whole team gets +6 Throw for the rest of the fight.",
              "short": "Team boost"},
    "pounce": {"name": "Pounce", "text": "Always goes first. Throw x1.4 damage.", "short": "Fast hit"},
    "tinsel_trap": {"name": "Tinsel Trap", "text": "Throw x0.5 damage and the rival loses 8 Throw for the fight.",
                    "short": "Weaken"},
    "avalanche": {"name": "Avalanche", "text": "Throw +15 damage for each of your snowed-under cards, plus your Throw.",
                  "short": "Comeback"},
    "snow_angel": {"name": "Snow Angel", "text": "Revive a snowed-under teammate at 40% Cheer (or heal this card 25%).",
                   "short": "Revive"},
    "sleigh_dash": {"name": "Sleigh Dash", "text": "Throw x1.0 damage, then swap in your healthiest teammate for free.",
                    "short": "Hit + swap"},
}

LEGENDS: dict[str, dict] = {
    r[0]: {"legend_id": r[0], "no": r[1], "name": r[2], "species": r[3], "house": r[4],
           "rarity": r[5], "rating": r[6], "ability": r[7], "portrait": r[8], "flavour": r[9]}
    for r in _ROSTER
}
SET_SIZE = len(LEGENDS)  # numbered cards; bosses are secret rares numbered after these


def legend(legend_id: str) -> dict:
    return LEGENDS[legend_id]


def by_rarity(rarity: str) -> list[str]:
    return [k for k, v in LEGENDS.items() if v["rarity"] == rarity]

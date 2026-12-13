#!/usr/bin/env python3
"""Names for called-up reserves (--extreme, both games). New single-word names, none of them an
original player name in either game (apply() in hk_rules.py / fb_rules.py asserts that against the
clean ROM). Football shows only the last word of a name on the substitution page, so every name is
one word; Football labels hold 8 characters, so names are at most 8 long."""

NAMES = [
    'Gristle', 'Rotgut', 'Pusbag', 'Scabbs', 'Wartface', 'Gnasher', 'Mangle', 'Ghast',
    'Gutsack', 'Slagjaw', 'Rustbolt', 'Sprocket', 'Gearjaw', 'Grinder', 'Ratchet', 'Piston',
    'Femur', 'Tibia', 'Marrow', 'Ribcage', 'Knuckles', 'Skullcap', 'Jawbone', 'Hollows',
    'Crypt', 'Wormwood', 'Mildew', 'Fester', 'Boil', 'Gangrene', 'Leech', 'Slobber',
    'Drool', 'Snot', 'Hork', 'Barf', 'Retch', 'Gag', 'Spleen', 'Kidney',
    'Gizzard', 'Tripe', 'Offal', 'Giblet', 'Grub', 'Sludge', 'Bog', 'Swampy',
    'Mucky', 'Grime', 'Soot', 'Cinder', 'Scorch', 'Blister', 'Welt', 'Bruise',
    'Lump', 'Gash', 'Scar', 'Stitch', 'Splint', 'Crutch', 'Hobble', 'Wobble',
    'Lurch', 'Shamble', 'Creep', 'Crawl', 'Grunt', 'Snarl', 'Growl', 'Howl',
    'Shriek', 'Wail', 'Moan', 'Groan', 'Gurgle', 'Hack', 'Wheeze', 'Cough',
    'Rivet', 'Sparky', 'Socket', 'Diesel', 'Tincan', 'Junker', 'Clunker', 'Dynamo',
    'Gasket', 'Torque', 'Servo', 'Chrome', 'Ohm', 'Bonesaw', 'Cleaver', 'Hatchet',
    'Machete', 'Shiv', 'Flail', 'Thorn', 'Barb', 'Tusker', 'Hogg', 'Mauler',
    'Thumper', 'Smasher', 'Gnaw', 'Chomp', 'Munch', 'Gobble', 'Pustule', 'Ulcer',
    'Abscess', 'Rickets', 'Mange', 'Scurvy', 'Plague', 'Fungus', 'Mold', 'Rash',
    'Bunion', 'Hernia', 'Pox', 'Cyst', 'Gout', 'Tumor', 'Lesion', 'Septic',
    'Bile', 'Ichor', 'Vermin', 'Roach', 'Tick', 'Flea', 'Louse', 'Gnat',
    'Mite', 'Larva', 'Carrion', 'Buzzard', 'Grackle', 'Rubble', 'Gravel', 'Mulch',
    'Sewage', 'Culvert', 'Gizmo', 'Bolter', 'Cogs', 'Dentbot', 'Nutcase', 'Lugnut',
    'Gloam', 'Murk', 'Dregs', 'Scum', 'Crust', 'Flake', 'Peel', 'Husk',
    'Rind', 'Gnarl', 'Knot', 'Burl', 'Snag', 'Splinter', 'Shard', 'Sliver',
    'Bludgeon', 'Cudgel', 'Truncheon', 'Shank', 'Gouge', 'Rend', 'Maul', 'Flay',
    'Skewer', 'Impale', 'Clobber', 'Wallop', 'Thrash', 'Pummel', 'Mash', 'Squash',
]


def pick(exclude, n=120, maxlen=8):
    """First n names that are not an original name or a word of one (case-insensitive) and fit maxlen."""
    ex = set()
    for e in exclude:
        ex.add(e.lower()); ex.update(w.lower() for w in e.replace('-', ' ').split())
    out = [s for s in NAMES if s.lower() not in ex and len(s) <= maxlen]
    assert len(out) >= n, (len(out), n)
    assert len({s.lower() for s in out}) == len(out), 'duplicate reserve name'
    return out[:n]

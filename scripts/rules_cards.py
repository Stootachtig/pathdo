"""Quick rules cards: written in plain language for Path-Doer (summaries, not book text)."""
import json, sys
OUT = sys.argv[1] if len(sys.argv) > 1 else 'public/lib'
R = [
 ("Degrees of success", "Checks",
  "Roll d20 + your modifier and compare with the DC.\n\n• **Critical success:** you beat the DC by 10 or more.\n• **Success:** you meet or beat the DC.\n• **Failure:** you roll below the DC.\n• **Critical failure:** you miss the DC by 10 or more.\n\nA natural 20 improves the result by one step; a natural 1 makes it one step worse."),
 ("Basic saving throws", "Checks",
  "When a spell or effect asks for a basic save, the result sets how much damage you take:\n\n• **Critical success:** no damage.\n• **Success:** half damage.\n• **Failure:** full damage.\n• **Critical failure:** double damage."),
 ("Multiple attack penalty", "Combat",
  "Every attack after the first in your turn gets harder.\n\n• **2nd attack:** −5 (−4 with an agile weapon).\n• **3rd and later attacks:** −10 (−8 with an agile weapon).\n\nIt applies to anything with the attack trait, including spells that make attack rolls and actions like Grapple, Shove and Trip. It resets at the start of your turn."),
 ("Flanking", "Combat",
  "You and an ally flank an enemy when you are on opposite sides of it: a line drawn between the centres of your two spaces passes through opposite sides or corners of the enemy's space.\n\nBoth of you must be able to act and must be able to reach the enemy with a melee attack.\n\nA flanked enemy is **off-guard** (−2 circumstance to AC) against melee attacks from you and that ally."),
 ("Cover", "Combat",
  "Something between you and the attacker gives cover.\n\n• **Lesser cover** (usually a creature in between): +1 circumstance bonus to AC.\n• **Standard cover:** +2 circumstance bonus to AC, Reflex saves against area effects, and Stealth checks to Hide, Sneak or avoid being found.\n• **Greater cover:** +4 to the same.\n\nThe **Take Cover** action (1 action) turns standard cover into greater cover, or gives you standard cover if you're next to something to hide behind. While prone, it gives greater cover against ranged attacks."),
 ("Dying, wounded and recovery", "Combat",
  "**Going down:** at 0 HP you're knocked out with **dying 1** (dying 2 if it was a critical hit or a critical failure). Add your **wounded** value.\n\n**Recovery check** at the start of each of your turns: a flat check with DC 10 + your dying value.\n• Critical success: dying −2. Success: dying −1. Failure: dying +1. Critical failure: dying +2.\n\nTaking damage while dying raises dying by 1, or by 2 for an enemy's critical hit or your critically failed save. At **dying 4** you die (lower if you're doomed).\n\nWhen dying ends, wounded goes up by 1. Healing above 0 HP ends dying and you wake up."),
 ("Hero points", "Checks",
  "You usually start each session with 1 Hero Point and can hold up to 3.\n\n• **Spend 1** to reroll a check you just made; you must use the new result.\n• **Spend all of them** (at least 1) when you're dying: you lose dying and are stable at 0 HP (still unconscious), and your wounded value doesn't go up."),
 ("Persistent damage", "Combat",
  "Ongoing damage like bleeding or burning. Take the damage at the end of each of your turns, then attempt a **DC 15 flat check** to end it.\n\nIf someone helps in a way that fits (for example by dousing the flames), the flat check DC drops to 10."),
 ("Seeing and being seen", "Senses",
  "• **Observed:** you see the creature clearly.\n• **Concealed:** fog, dim shapes and the like. Targeting it needs a **DC 5 flat check** or the attack misses.\n• **Hidden:** you know which square it's in but can't see it. You're off-guard to it, and targeting it needs a **DC 11 flat check**.\n• **Undetected:** you don't know where it is. Guess a square; the attack also needs a DC 11 flat check.\n• **Unnoticed:** you don't even know it's there.\n\nUse **Seek** to find hidden and undetected creatures."),
 ("Difficult terrain", "Movement",
  "Rubble, deep snow, crowds and similar ground.\n\n• **Difficult terrain:** each square costs 5 extra feet of movement.\n• **Greater difficult terrain:** each square costs 10 extra feet.\n\nYou can't Step into difficult terrain."),
 ("Falling", "Movement",
  "When you fall more than 5 feet, you take bludgeoning damage equal to half the distance you fell, in feet, and you land prone if you took damage.\n\nSoft landings like water can reduce the damage. **Grab an Edge** (reaction) can stop the fall or make it count as shorter."),
 ("Initiative and turn order", "Combat",
  "At the start of a fight everyone rolls initiative, usually a Perception check (sometimes a skill like Stealth). Highest goes first.\n\nOn your turn you get 3 actions and 1 reaction. At the start of your turn your reaction refreshes, and effects that last 'until the start of your next turn' end.\n\n• **Delay:** step out of the order and come back later.\n• **Ready (2 actions):** prepare one action to use as a reaction when a trigger you name happens."),
 ("Aid another", "Checks",
  "Prepare to help an ally on your turn, then use your reaction to Aid when they make the check. Attempt a check (usually the same skill or an attack) against **DC 15**.\n\n• **Critical success:** +2 circumstance bonus to their check (+3 if you're a master, +4 if legendary).\n• **Success:** +1.\n• **Critical failure:** −1."),
 ("Counteracting", "Magic",
  "Dispelling or overpowering an effect uses a counteract check: usually your spell attack roll, or the modifier the effect gives.\n\nCompare **counteract ranks** (a spell's rank; for other things, half the level rounded up):\n• **Critical success:** works if the target's rank is at most yours + 3.\n• **Success:** works if it's at most yours + 1.\n• **Failure:** works only if the target's rank is lower than yours.\n• **Critical failure:** doesn't work."),
 ("Afflictions: poisons and diseases", "Magic",
  "An affliction has stages. When exposed, you attempt a save: on a failure you go to stage 1, on a critical failure to stage 2.\n\nAfter each stage's interval, save again:\n• Critical success: down 2 stages. Success: down 1. Failure: up 1. Critical failure: up 2.\n\nGoing below stage 1 ends the affliction. Some have a maximum duration."),
 ("Bulk and encumbrance", "Gear",
  "Items have a Bulk value; 10 light (L) items count as 1 Bulk, and negligible items count for nothing.\n\n• You're **encumbered** when you carry more than 5 + your Strength modifier: clumsy 1 and −10 feet to all your Speeds.\n• You can't carry more than 10 + your Strength modifier.\n\nPath-Doer tracks this for you on the Gear tab."),
 ("Shield Block", "Combat",
  "Reaction, needs a raised shield (Raise a Shield is 1 action and lasts until the start of your next turn).\n\nWhen you'd take physical damage from an attack, the shield absorbs damage up to its **Hardness**. You and the shield each take whatever is left.\n\nAt its broken threshold the shield is **broken** and gives no AC bonus until repaired; at 0 HP it's destroyed."),
]
out = [{'i': f'r{i+1:x}', 'n': n, 'k': 'rule', 'c': c, 'd': d} for i, (n, c, d) in enumerate(R)]
json.dump(out, open(OUT + '/rules.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(out))

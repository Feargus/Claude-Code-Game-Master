# Netrunning

In a world that plays with it (the package `system-netrunning`), every house of any size has a computer
system, and nobody gets into it from outside. One has to be in the house and plug a deck into a **port**: a
console, a till, a socket behind a freezer. What follows is a **run**, a stealthy search through a maze, while the
body sits at the port and the house goes on around it.

## What you see

The runner is an **icon** on a map of **nodes**. The map is what their deck shows, and as long as the run
lasts it stands at the end of every reply:

```
St Brannock Net, trace 31 %: flickering
Reception ✓
├─ Cameras ↔ Doors
└─ ◉ Dr Hale
   ├─ Doors ↔ Cameras  ◆ watchdog → Dr Hale
   └─ Records ⊘  ◆ gatekeeper
```

◉ is the icon, ✓ a node it has read, ⊘ one behind a lock, ↔ a link besides, ◆ the ICE and where it is
going. A script draws it from the records, with nothing on it that the runner hasn't seen. A node gives its name
away from next door; what it holds, only a look into it.

## What you can do

Whatever you say is one of a few things, and one roll of Netrunning:

| | Noise |
|---|---|
| look around: more of the map | 5 |
| read what a node holds | 10 |
| break the lock on a link | 15 |
| change what stands in a node, or work what hangs on it (a door, a camera) | 20 |
| make a node yours for good | 30 |
| hide from ICE, or fight it | 0 |

Going along the links and waiting take a moment, but no roll. Pulling the plug is free, unless ICE holds you.

**The trace** grows by the noise less the quality of the roll, so a good runner is a quiet one, and what fails can
simply be tried again as long as you dare. It says how plainly the system sees you: from 26 % on the ICE
comes to look where you last made a noise, from 51 it hunts you, from 76 all of it, twice as fast, and at 100
you are thrown out, with a wound that is felt for days. Outside it fades, by about 25 a day.

**The ICE** goes its rounds, a node with everything you do. A script moves it, not the GM, so it comes when it comes. Where
it meets you, you choose: hide, fight, or leave. Its bite makes the trace jump and your nerves play up (jerking
hands, a tilting room, words that don't come), and then it holds you, until you shake it off or somebody tears
out the plug. Black ICE goes for the brain, and can kill.

## The maze

A system is laid out before anybody plugs in, by the agent `site-architect` or, a small one, by the GM
(`systems.md` of the package). What is in it is settled then. In every node lies one thing: something of use, a
piece of the house's life, or a trail that leads on, to a hidden link, a person, a port in another room. The best
of it lies deep, and is often reached only from a port that is hard to get to, so a run can take you through the
house as well.

A machine with nothing around it (a handheld, a single lock) is no run, but one roll.

## Who can

Anybody with a deck and a cable may try. Who hasn't learned it can **hire a runner:** their actor says what the
icon does, and you are the hands, who carries a relay to the port, keeps the corridor and holds the head that
shakes. Or buy a **daemon** on a stick, which does one thing by itself.

## What is left behind

How far the trace got says who may come to know of it: nobody, somebody who goes through the logs, the
owner by now, or men on their way to the port. That is a fact like any other, and what comes of it is up to those who hold it.

## In the code

`lib/nets.py` keeps the systems (`nets.json`), `lib/net_run.py` the run, the trace and the map, `lib/net_ice.py`
the ICE. What the icon does is a skill contest like any other, with `--net` and what it is. The numbers: [levers](../levers.md).

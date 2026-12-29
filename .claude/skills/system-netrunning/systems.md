# Laying out a computer system

For whoever lays one out before a run: the agent `site-architect`, or the GM for a small one. A system is a maze to be decoded. It gives away piece by piece what its owner does, and the best of it lies where nobody gets without having understood something first.

## Save it

All of it in one call; given again under the same name, it is laid out anew.

```
bash tools/gm-net.sh build "St Brannock Net" <<'EOF'
{"text": "The clinic's own system, bought cheap and patched for years.",
 "nodes": [
  {"name": "Reception", "dc": 15, "text": "Who waits, who is late, who was told to come back tomorrow. The night nurse plays patience in a window of her own."},
  {"name": "Cameras", "dc": 15, "text": "Entrance, stairs, ward, yard. The yard has shown the same rain since Tuesday."},
  {"name": "Dr Hale", "dc": 20, "text": "Her mail. For the third time she asks the caretaker to leave the cold room off his rounds: its key hangs in the cellar. HIDDEN: a buyer signs with a drawing of a heron."},
  {"name": "Doors", "dc": 20, "text": "Every lock in the house but one: there is no cold room on the list."},
  {"name": "Records", "dc": 20, "text": "Patients by name. Eleven were discharged on nights when nobody was on duty."},
  {"name": "Cold Room", "dc": 25, "text": "Eleven names, blood groups and weights, and a price beside each."}],
 "links": [["Reception", "Cameras"], ["Reception", "Dr Hale"], ["Cameras", "Doors"], ["Dr Hale", "Doors"], ["Dr Hale", "Records", "locked: 20"]],
 "ports": [{"at": "St Brannock's Clinic", "node": "Reception", "what": "the terminal at the front desk"},
           {"at": "St Brannock's Clinic#Cellar", "node": "Cold Room", "what": "hidden: a socket behind the freezers (Awareness 20)"}],
 "ice": [{"as": "watchdog", "round": ["Cameras", "Doors", "Dr Hale", "Reception"]}, {"as": "gatekeeper", "round": ["Records"]}],
 "alarms": [{"at": 51, "text": "The front desk asks the night nurse who else is logged in: she looks up."},
            {"at": 76, "text": "The caretaker's handheld rings, and the cellar door falls shut."}]}
EOF
```

- **`nodes`:** `dc` is the difficulty of anything one does there: 15 what anybody in the house may see, 20 what is the house's own, 25 what it guards, 30 what it would do harm for. `text` is what stands there. After `HIDDEN:` comes what only a good look shows.
- **`links`:** open, or with a third word: `"locked: 20"`, or `"hidden: …"` with what gives it away.
- **`ports`:** `at` is a place on record in the house, `node` where one comes out. The places come first (`gm-location.sh add`).
- **`ice`:** `as` is a kind from `gm-mob.sh list`. Its `round` goes from node to node along the links; one of a single node stands guard there.
- **`alarms`:** what the house does when the trace gets that far. Look who is there at that hour.

## How much

| What it belongs to | Nodes | ICE |
|---|---|---|
| a shop, a motel, a gang's back room | 3 to 5 | one watchdog, or none |
| a clinic, a precinct, a newspaper | 6 to 8 | two; a gatekeeper before what matters |
| a headquarters, a bank, a laboratory | 9 to 12, in two or three parts | three, one of them black ICE if somebody there would accept a corpse |

## What makes it worth a look

- **One thing in each node,** and three sorts of them:
  - *something of use* here and now: doors, cameras, lifts, the file they came for;
  - *life:* a rota, a quarrel about towels, a joke in the mail, with one detail that rings true. It makes the house real, and often says more than it seems to;
  - *a trail:* what points on, to a link that isn't on the map, to a port in another room, to a person, to a thing in the house.
- **What they came for lies deep:** at least three links from the easy port, behind a lock, ICE, or a port that is hard to get to. Something on the way tells how one gets there. Never leave them with a wall and no trail.
- **A name says what one sees from next door** ("Dr Hale", "Cold Room"), not what is wrong with it.
- **Loops,** so that one can go round the ICE, and a dead end or two.
- **The easy port** is where people come and go, and leads into the shallow part. The good one is where one shouldn't be.
- **It is this world's:** look up the owner, their people and their secrets (`gm-note.sh find --about "<them>"`, `gm-plot.sh list`). What stands in the nodes agrees with what is on record, and leads on from it.

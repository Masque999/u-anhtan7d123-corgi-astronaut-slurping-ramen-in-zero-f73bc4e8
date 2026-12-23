# Corgi Astronaut Slurping Ramen in Zero Gravity

[![make.fun](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)

A make.fun bounty entry: `main.py` (pure Python standard library, no
dependencies) programmatically renders one original 1024x1024 picture of a
cheerful corgi in a tiny astronaut spacesuit, floating in zero gravity beside
a porthole window overlooking Earth while slurping instant ramen with
chopsticks — noodle strand, flying broth droplets, escaped narutomaki, egg
and spring onions included.

The renderer draws at 2x with hand-rolled shape primitives, box-downsamples
for anti-aliasing, and writes the PNG itself with `zlib`/`struct`. It is
deterministic (fixed seed) and writes only to `$MAKEFUN_OUTPUT_DIR`
(default `/output`) as `entry.png`.

Run it:

```sh
python3 -P -s main.py
```

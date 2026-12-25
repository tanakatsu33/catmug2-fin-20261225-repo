[![make.fun · u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![rank](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/tanakatsu33/catmug2-fin-20261225-repo/rank.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![reward](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/tanakatsu33/catmug2-fin-20261225-repo/reward.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)

# Saint Whiskers and the Coffee Moustache

A cream-coloured cat sits perfectly upright in a warm kitchen, paws together, halo floating overhead, gazing heavenward with enormous innocent eyes. It clearly did not knock over that mug.

It does, however, have a coffee moustache. And the tipped-over mug in the foreground is still draining into a puddle that ends exactly at its paws.

## Render

Python 3 standard library only: no Pillow, no assets, no network, no randomness, no clock. Every run produces the same image.

```sh
python3 main.py                          # writes /output/entry.png
MAKEFUN_OUTPUT_DIR=out python3 main.py   # writes out/entry.png
```

The scene is rasterised at 3072 × 3072 with a small nonzero-winding scanline filler, box-filtered down 3× to a smooth 1024 × 1024 RGB PNG (under 1 MiB), and encoded with `zlib`.

## License

MIT. See [LICENSE](LICENSE).

# The flicker (why this repo won't fix it)

The reference TV flickers. This note records the investigation so nobody re-chases it
through software.

## Verdict

**Hardware fault.** Across Samsung's own community forums, iFixit, and Tom's Guide,
Frame-TV flicker consistently traces to one of:

1. **One Connect cable** — bends, pinches, or a marginal seat at either end. Cheapest
   to rule out: reseat both ends, inspect the run behind the mount.
2. **One Connect box** — failing capacitors (sometimes a clicking noise) or burnout.
   Swapping it fixed some owners; didn't fix others. Boxes are hard to source.
3. **Backlight / LED driver / T-con link** — on these panels the T-con is often
   integrated into the panel, so it isn't separately replaceable. Reseating internal
   ribbon cables stopped the flicker for some.

No service-menu "hack" for flicker was found, and the service menu can change panel
safety limits — not worth it.

## Software levers worth trying first (on the TV itself)

- Run the built-in **Picture Test**: Settings → Support → Device Care → Self Diagnosis.
  If the test pattern also flickers, it's internal hardware. If steady, it's a
  source/setting.
- **Firmware update** (Settings → Support → Software Update) — some builds had a
  flicker bug.
- Turn **off** auto-dimming: Brightness Optimization, Energy Saving Solution, contrast
  enhancer, and Auto Motion Plus. Auto-dimming often reads as flicker.
- In Art Mode: disable the brightness/motion sensors.

## Parts economics (out of warranty)

- Board repair kit (main + power + sub-boards, **not** LED strips): ~$63–72
  (ShopJimmy, TVPartsToday) for `QN65LS03DAFXZA`.
- LED backlight strips: ~$28–35/strip on eBay (needs full set + panel teardown).
- One Connect box (`BN91-…`): listed at PartStore, price/stock not shown; historically
  scarce.

Given the plan to replace the set anyway, a ~$70 board kit is the only cheap gamble;
strip/panel work is a real teardown.

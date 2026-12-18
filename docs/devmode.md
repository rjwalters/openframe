# Developer mode & sideloading

Dev mode lets you install custom Tizen `.wgt` apps. It is **off** on the reference TV
(`developerMode: 0`) and can only be enabled from the TV itself — not over the network.

## Enable on the TV

1. On the TV: open **Apps**.
2. With the on-screen Apps panel focused, press on the remote: `1 2 3 4 5`.
3. A **Developer mode** dialog appears → toggle **On**.
4. Enter the **IP of the dev machine** (this Mac) that will push apps.
5. Reboot the TV.

After reboot the TV listens on `:8080` for Tizen's `sdb` debug bridge.

## Connect from the Mac

Requires Tizen Studio / `sdb` (part of the Tizen CLI). Then:

```bash
sdb connect <tv-ip>                # TV LAN IP; should report "connected"
sdb devices                        # confirm it shows up
sdb install path/to/app.wgt        # push a signed widget
```

Signing `.wgt` packages needs a Samsung author/distributor certificate created in
Tizen Studio's Certificate Manager.

## Notes / unknowns to fill in

- [ ] Confirm `sdb connect` works on this TV after enabling dev mode.
- [ ] Record the exact Tizen Studio / `tizen` CLI version used.
- [ ] Dev mode sometimes auto-disables after a period of inactivity — note if it does.

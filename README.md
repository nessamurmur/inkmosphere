# Original app history

This branch preserves the original app commits. The main branch contains the same source tree in a new GitHub commit.

## Restore a fresh copy

Download the bundle from this branch. Run these commands from the folder that contains it.

```sh
echo '6caed883bd1c418ad9347a1aab15562a40ae3ccc2e562306b68c6b0f972138ad  inkmosphere.bundle' | sha256sum --check -
git clone inkmosphere.bundle inkmosphere-restored
cd inkmosphere-restored
git bundle verify ../inkmosphere.bundle
git fsck --full
git rev-parse HEAD
```

The restored head should be `afb48e24942c942bceffec22588461edcd6194d4`.

See the restored README for the Linux build, the two-line example and the verification commands.

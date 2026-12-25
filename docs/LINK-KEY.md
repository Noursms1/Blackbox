# The link key

The digest that links a verification to a proposal is an HMAC, and the key is not in the
database. Why that is so is in `blackbox/linkdigest.py`; this file is the contract of the key
itself, because a key with an unstated contract is a key nobody can rotate.

## Where it lives

`<BLACKBOX_HOME>/link.key`, beside the database and never inside it. Created on first use with
the mode set at creation, not set afterwards, and never written over: an existing file is read,
not replaced. A test asserts both, because "created once" is a property of the call, not of the
comment above it.

## What a row records

Every digest records the algorithm that made it, and the algorithm names the **key generation**:
`hmac-sha256:<8 hex>`, a fingerprint of the key, not the key. A row that records the bare family
name was written before generations were recorded; a row that records `sha256` was written before
the key existed and is refused by name at verify and at apply.

## Rotation

`blackbox repo key --rotate` retires the current key and creates the next one:

- the old key is kept, at `link.key.retired-<its id>`, because a rotation that destroys the old
  key destroys the only way to read what was recorded under it;
- nothing is written over: an existing retired file is a refusal, and so is an existing live key;
- a rotation with no key present is a refusal, because creating one would report a rotation that
  did not happen.

**A rotation invalidates the rows made under the old key by name.** A proposal records the
generation that made its digest, so an apply of it afterwards refuses `digest_key_rotated` and
names both generations, instead of reporting a patch that changed. That distinction is the whole
point: a mismatch that is really a rotation sends the reader to the patch, and the patch is fine.

## What this does not claim

- **The key file's mode is a POSIX property.** `0600` is set at creation and asserted by a test
  on this platform. On a platform that cannot express it, this build refuses the key by name -
  `link_key_permission_unsupported` - rather than holding a key whose permissions nobody can
  name. The alternative the ruling allows, an equivalent ACL proven by a test on that platform,
  is not written.
- **A retired key is kept on disk.** Rotation is not deletion, and nothing here claims the old
  key is unusable: it is the key that can still read the rows it made. Deleting it is a decision
  nobody has taken.
- **The generation is a fingerprint, not a proof of the key.** Two keys sharing an 8-hex prefix
  would be indistinguishable by name. That is a collision on 32 bits, and it is stated rather
  than assumed away.

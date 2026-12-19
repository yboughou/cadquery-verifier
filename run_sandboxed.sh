#!/usr/bin/env sh
# Run one untrusted CadQuery script inside the locked-down container.
#
#   docker build -t cadquery-verifier .
#   ./run_sandboxed.sh < script.py
#
# The image decides what is installed; these flags decide what a script can
# reach. Each one is a separate layer behind the source screen and the
# worker's RLIMIT_FSIZE.
set -eu

IMAGE="${IMAGE:-cadquery-verifier}"

# --network none          no network at all
# --read-only             root filesystem is read-only...
# --tmpfs /tmp            ...except a small, non-executable scratch area
# --cap-drop ALL          no Linux capabilities
# --security-opt no-new-privileges   setuid binaries can't raise privileges
# --pids-limit            stops fork bombs
# --memory / --cpus       one script can't starve the host
# -i                      script arrives on stdin; JSON report leaves on stdout
exec docker run --rm -i \
  --network none \
  --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --pids-limit 64 \
  --memory 2g --memory-swap 2g \
  --cpus 1 \
  "$IMAGE"

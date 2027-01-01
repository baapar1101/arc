#!/usr/bin/env bash
# Required Flutter SDK for this repo. Update these values together with
# hesabixUI/hesabix_ui/.metadata and the internal tarball on shell.hesabix.ir.
# Sourced by update/ensure scripts; safe to source from deploy/build scripts.

HESABIX_FLUTTER_VERSION="${HESABIX_FLUTTER_VERSION:-3.50.4}"
HESABIX_FLUTTER_REVISION="${HESABIX_FLUTTER_REVISION:-fd84ba6db81a704a5cc59ea539c3ecc244c930b3}"
HESABIX_FLUTTER_SDK_TARBALL_URL="${HESABIX_FLUTTER_SDK_TARBALL_URL:-https://shell.hesabix.ir/flutter_linux_${HESABIX_FLUTTER_VERSION}-stable.tar.xz}"

#!/usr/bin/env bash
# Build in a new scratch directory, sharing the original TTree writer.
set -euo pipefail
if [ "$#" -ne 3 ]; then
    echo "Usage: $0 LOCAL_ROOT_OUTPUT_DIR SOURCE.f NEW_BUILD_DIR" >&2
    exit 2
fi
bridge=$(cd "$(dirname "$0")" && pwd)
toolkit=$(cd "$1" && pwd)
source=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
writer="$toolkit/src/FluLib.cpp"
writer_hash=159c3a1aa7d2fb3ff08f7aab9c7124e0cb58b963e4ff17137fd2f2a0a28c3ff3
printf '%s  %s\n' "$writer_hash" "$writer" | shasum -a 256 -c
fluka=$(fluka-config --path)
fc=$(fluka-config --compiler)
mkdir "$3"
cd "$3"
cp "$bridge/mgdraw.f" "$bridge/usrini.f" "$bridge/usrout.f" "$bridge/stupre.f" "$bridge/stuprf.f" .
cp "$source" source.f
for routine in mgdraw usrini usrout source stupre stuprf; do
    "$fluka/bin/fff" "$routine.f"
done
read -ra root_cflags <<< "$(root-config --cflags)"
# root-config supplies ABI flags; keep validation's finite-value checks intact.
"${CXX:-c++}" "${root_cflags[@]}" -O2 -fno-fast-math -Wall -Wextra -c "$bridge/scoring.cc" -o scoring.o
"${CXX:-c++}" "${root_cflags[@]}" -O2 -fno-fast-math -c "$writer" -o FluLib.o
# Match the installed lfluka -d ordering: the interface objects override the
# base-library stubs, and rQMD/DPMJET need the final repeated FLUKA archive.
# COALESCE and secondary ion reactions require these models even in replay.
read -ra model_interfaces <<< "$(fluka-config --intobjs)"
read -ra fluka_libs <<< "$(fluka-config --libpath) $(fluka-config --rqmdlib) $(fluka-config --lib) $(fluka-config --dpmlib) -lfluka"
rootlib=$(root-config --libdir)
case "$(uname -s)" in
    Darwin) cxx_runtime=-lc++ ;;
    *) cxx_runtime=-lstdc++ ;;
esac
"$fc" -o graal_fluka source.o mgdraw.o usrini.o usrout.o stupre.o stuprf.o scoring.o FluLib.o \
    "${model_interfaces[@]}" "${fluka_libs[@]}" -L"$rootlib" -Wl,-rpath,"$rootlib" -lTree -lRIO -lCore "$cxx_runtime"

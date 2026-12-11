#!/usr/bin/env bash
# Rotor ve stator firmware'ini derler ve Pico'lara yükler.
#
#   ./pico_yukle.sh                  ikisini de derle, sırayla yükle (önce stator, sonra rotor)
#   ./pico_yukle.sh stator|rotor     yalnızca biri (önerilmez: ikisi aynı sürümde olmalı)
#   ./pico_yukle.sh --derle          yalnızca derle, yükleme
#   ./pico_yukle.sh --kaynak <ref>   çalışma klasörü yerine bir git sürümünden derle
#                                    (geri dönmek için, ör. --kaynak firmware-protokol2)
#
# ÖNEMLİ: rotor ve stator AYNI sürümde olmalı (paket boyları sürüme göre
# değişir). Bilgisayar programı protokol 2 ve 3 firmware'iyle çalışır; eski
# bilgisayar programı (bu daldan önceki) protokol 3 firmware'iyle ÇALIŞMAZ.
#
# Pico SDK: PICO_SDK_PATH, yoksa ~/.pico-sdk/sdk/2.2.0.
# Yükleme: Pico, BOOTSEL düğmesine basılı tutularak USB'ye takılır; "RP2350"
# adlı sürücü görünür ve .uf2 oraya kopyalanır. (USB destekli bir picotool
# kuruluysa önce o denenir.)
set -euo pipefail

BURASI=$(cd "$(dirname "$0")" && pwd)
KOK=$(git -C "$BURASI" rev-parse --show-toplevel)

hedefler=()
yalniz_derle=0
kaynak=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        rotor|stator) hedefler+=("$1") ;;
        --derle) yalniz_derle=1 ;;
        --kaynak) kaynak=${2:?--kaynak bir git sürümü ister}; shift ;;
        *) echo "Bilinmeyen seçenek: $1" >&2; exit 2 ;;
    esac
    shift
done
[[ ${#hedefler[@]} -eq 0 ]] && hedefler=(stator rotor)

# --- Araçlar ----------------------------------------------------------------
export PICO_SDK_PATH=${PICO_SDK_PATH:-$HOME/.pico-sdk/sdk/2.2.0}
if [[ ! -f "$PICO_SDK_PATH/pico_sdk_init.cmake" ]]; then
    echo "HATA: Pico SDK bulunamadı ($PICO_SDK_PATH)." >&2
    exit 1
fi
CMAKE=""
for c in cmake /usr/bin/cmake; do  # /usr/local/bin/cmake bu dizüstünde bozuk (libssl 1.1)
    if command -v "$c" >/dev/null && "$c" --version >/dev/null 2>&1; then CMAKE=$c; break; fi
done
[[ -n "$CMAKE" ]] || { echo "HATA: çalışan bir cmake yok." >&2; exit 1; }

# --- Kaynak -----------------------------------------------------------------
if [[ -n "$kaynak" ]]; then
    SURUM=$(git -C "$KOK" rev-parse --short "$kaynak^{commit}")
    AGAC="${TMPDIR:-/tmp}/pico_yukle_$SURUM"
    [[ -d "$AGAC" ]] || git -C "$KOK" worktree add --detach "$AGAC" "$SURUM" >/dev/null
    FW="$AGAC/donen_bobin"
    DERLEME="$FW/build_pico_yukle"
else
    SURUM="$(git -C "$KOK" rev-parse --short HEAD)$(git -C "$KOK" diff --quiet -- donen_bobin/src donen_bobin/include donen_bobin/lib || echo '+degisiklik')"
    FW="$BURASI"
    DERLEME="$FW/build_pico_yukle"   # VS Code'un build/ klasörüne dokunmamak için ayrı
fi
PROTOKOL=$(sed -n 's/^#define MGF_PROTOCOL_VERSION *\([0-9]*\).*/\1/p' "$FW/include/mgf_protocol.h")

# --- Derleme ----------------------------------------------------------------
echo "Derleniyor: ${hedefler[*]} — sürüm $SURUM, protokol $PROTOKOL ($DERLEME)"
"$CMAKE" -S "$FW" -B "$DERLEME" -DCMAKE_BUILD_TYPE=Release >/dev/null
"$CMAKE" --build "$DERLEME" -j"$(nproc)" --target "${hedefler[@]}"
for h in "${hedefler[@]}"; do
    [[ -f "$DERLEME/$h.uf2" ]] || { echo "HATA: $DERLEME/$h.uf2 oluşmadı." >&2; exit 1; }
done
echo "Derleme tamam: $(cd "$DERLEME" && ls "${hedefler[@]/%/.uf2}" | tr '\n' ' ')"
[[ $yalniz_derle -eq 1 ]] && exit 0

# --- Yükleme ----------------------------------------------------------------
PICOTOOL=""
if command -v picotool >/dev/null && picotool help load >/dev/null 2>&1; then PICOTOOL=picotool; fi

# BOOTSEL sürücüsünün bağlandığı yeri bekler (Pico 2'de etiketi RP2350)
surucu_bekle() {
    local i yer
    for ((i = 0; i < 240; i++)); do
        yer=$(findmnt -rn -o TARGET -S LABEL=RP2350 2>/dev/null | head -1 || true)
        [[ -n "$yer" ]] && { echo "$yer"; return 0; }
        sleep 0.5
    done
    return 1
}

yukle() {
    local h=$1 uf2="$DERLEME/$1.uf2"
    echo
    echo "=== $h ==="
    echo "Yalnızca $h Pico'sunu USB ile bağlayın (diğerini çıkarın), BOOTSEL düğmesine"
    echo "basılı tutarak takın. Veri taşıyan bir kablo olmalı (yalnız şarj kablosu olmaz)."
    read -rp "Hazır olunca Enter... " _
    if [[ -n "$PICOTOOL" ]] && "$PICOTOOL" load -x -f "$uf2"; then
        echo "$h yüklendi (picotool)."
        return
    fi
    echo "RP2350 sürücüsü bekleniyor (120 s)..."
    local yer
    yer=$(surucu_bekle) || { echo "HATA: RP2350 sürücüsü görünmedi (lsusb'de 2e8a var mı?)." >&2; exit 1; }
    cp "$uf2" "$yer/" && sync
    echo "$h yüklendi ($yer)."
}

for h in "${hedefler[@]}"; do
    yukle "$h"
done
if [[ ${#hedefler[@]} -eq 1 ]]; then
    echo
    echo "UYARI: yalnızca ${hedefler[0]} yüklendi. Diğer Pico da aynı sürüme getirilmeden sistem doğru çalışmaz."
fi
echo
echo "Bitti (sürüm $SURUM, protokol $PROTOKOL). Doğrulama: README_SURUM.md, 'Firmware yükledikten sonra'."

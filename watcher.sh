#!/bin/bash
DATA_DIR="/data"
WATCH_DIR="${DATA_DIR}/watch"
PACKED_DIR="${DATA_DIR}/packed"
ORIGINALS_DIR="${DATA_DIR}/originals"
UNPACKED_DIR="${DATA_DIR}/unpacked"
DONE_DIR="${DATA_DIR}/done"
FAILED_DIR="${DATA_DIR}/failed"
TMP_PACK_DIR="${DATA_DIR}/.tmp_pack"
TMP_UNPACK_DIR="${DATA_DIR}/.tmp_unpack"

CONFIG_FILE="/app/settings.env"
STATUS_FILE="/app/status.json"
HISTORY_FILE="/app/history.jsonl"
STATS_FILE="/app/stats.json"

mkdir -p "$WATCH_DIR" "$PACKED_DIR" "$ORIGINALS_DIR" "$UNPACKED_DIR" "$DONE_DIR" "$FAILED_DIR" "$TMP_PACK_DIR" "$TMP_UNPACK_DIR"
rm -rf "${TMP_PACK_DIR:?}"/* "${TMP_UNPACK_DIR:?}"/*

write_status() {
    local state="$1"
    local item="$2"
    python3 -c '
import json, os, sys, time
path = sys.argv[1]
tmp = path + ".tmp"
data = {
    "state": sys.argv[2],
    "item": sys.argv[3],
    "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")
}
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False)
os.replace(tmp, path)
' "$STATUS_FILE" "$state" "$item"
}

update_stats() {
    local status="$1"
    local size_bytes="${2:-0}"
    python3 -c '
import json, os, sys, time
path = sys.argv[1]
status = sys.argv[2]
size_bytes = int(sys.argv[3]) if sys.argv[3].isdigit() else 0
data = {"ok_count": 0, "err_count": 0, "total_bytes": 0, "reset_at": ""}
if os.path.exists(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            if isinstance(loaded, dict):
                data.update(loaded)
    except Exception:
        pass
if status == "OK":
    data["ok_count"] = int(data.get("ok_count", 0)) + 1
    data["total_bytes"] = int(data.get("total_bytes", 0)) + size_bytes
else:
    data["err_count"] = int(data.get("err_count", 0)) + 1
tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False)
os.replace(tmp, path)
' "$STATS_FILE" "$status" "$size_bytes"
}

append_history() {
    local mode="$1"
    local source_name="$2"
    local archive_name="$3"
    local volumes="$4"
    local size_bytes="$5"
    local status="$6"
    local error_msg="$7"
    python3 -c '
import json, sys, time
path = sys.argv[1]
entry = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "mode": sys.argv[2],
    "source": sys.argv[3],
    "archive": sys.argv[4],
    "volumes": int(sys.argv[5]) if sys.argv[5].isdigit() else 0,
    "size_bytes": int(sys.argv[6]) if sys.argv[6].isdigit() else 0,
    "status": sys.argv[7],
    "error": sys.argv[8]
}
with open(path, "a", encoding="utf-8") as f:
    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
' "$HISTORY_FILE" "$mode" "$source_name" "$archive_name" "$volumes" "$size_bytes" "$status" "$error_msg"
}

safe_move() {
    local src="$1"
    local dest_dir="$2"
    [ ! -e "$src" ] && return 0
    local base
    base=$(basename "$src")
    local dest="${dest_dir}/${base}"
    if [ -e "$dest" ]; then
        dest="${dest_dir}/${base}_$(date +'%Y%m%d_%H%M%S')"
    fi
    mv "$src" "$dest"
}

load_config() {
    unset APP_MODE COMPRESS_LEVEL CPU_THREADS SPLIT_SIZE ARCHIVE_PASSWORD DELETE_AFTER_UNPACK
    [ -f "$CONFIG_FILE" ] && source "$CONFIG_FILE"
    APP_MODE="${APP_MODE:-packer}"
    COMPRESS_LEVEL="${COMPRESS_LEVEL:-5}"
    CPU_THREADS="${CPU_THREADS:-1}"
    SPLIT_SIZE="${SPLIT_SIZE-100m}"
    ARCHIVE_PASSWORD="${ARCHIVE_PASSWORD-12345}"
    DELETE_AFTER_UNPACK="${DELETE_AFTER_UNPACK:-false}"
}

generate_manifest() {
    local work_dir="$1"
    local archive_name="$2"
    local manifest_file="${work_dir}/${archive_name}.sha256"

    shopt -s nullglob
    local files=("${work_dir}/${archive_name}.7z"*)
    shopt -u nullglob

    local count=${#files[@]}
    local total_bytes=0
    local part_lines=""
    local f b sz

    for f in "${files[@]}"; do
        b=$(basename "$f")
        sz=$(stat -c%s "$f" 2>/dev/null || wc -c < "$f" | tr -d ' ')
        total_bytes=$((total_bytes + sz))
        part_lines="${part_lines}# PartSize: ${b}=${sz}"$'\n'
    done

    {
        printf '# Archive: %s.7z\n' "$archive_name"
        printf '# Created: %s\n' "$(date +'%Y-%m-%d %H:%M:%S')"
        printf '# Parts: %s\n' "$count"
        printf '# TotalBytes: %s\n' "$total_bytes"
        printf '%s' "$part_lines"
        printf '# Verify (Linux): sha256sum -c %s.sha256\n' "$archive_name"
        printf '# Verify (macOS): shasum -a 256 -c %s.sha256\n' "$archive_name"
        (
            cd "$work_dir" || exit 1
            for f in "${files[@]}"; do
                sha256sum "$(basename "$f")"
            done
        )
    } > "$manifest_file"
}

process_packer_target() {
    local TARGET="$1"
    local BASENAME
    BASENAME=$(basename "$TARGET")

    case "$BASENAME" in
        .DS_Store|._*|*.tmp|*.part|.~*|.gitkeep) return ;;
    esac

    sleep 2
    if [ ! -e "$TARGET" ]; then return; fi

    load_config

    if [ -d "$TARGET" ]; then
        write_status "waiting" "$BASENAME"
        while true; do
            [ ! -e "$TARGET" ] && break
            SIZE1=$(du -sb "$TARGET" 2>/dev/null | cut -f1)
            sleep 5
            [ ! -e "$TARGET" ] && break
            SIZE2=$(du -sb "$TARGET" 2>/dev/null | cut -f1)
            if [ "$SIZE1" == "$SIZE2" ] && [ -n "$SIZE1" ]; then
                sleep 5
                [ ! -e "$TARGET" ] && break
                SIZE3=$(du -sb "$TARGET" 2>/dev/null | cut -f1)
                if [ "$SIZE2" == "$SIZE3" ]; then break; fi
            fi
        done
    fi

    if [ ! -e "$TARGET" ]; then
        write_status "idle" ""
        return
    fi

    local SRC_SIZE
    SRC_SIZE=$(du -sb "$TARGET" 2>/dev/null | cut -f1)
    SRC_SIZE="${SRC_SIZE:-0}"

    local ARCHIVE_NAME="archive_$(date +'%Y%m%d_%H%M%S')_$(openssl rand -hex 4)"
    local SEVENZ_ARGS=(-mx="${COMPRESS_LEVEL}" -mmt="${CPU_THREADS}")
    [ -n "$SPLIT_SIZE" ] && SEVENZ_ARGS+=(-v"${SPLIT_SIZE}")
    [ -n "$ARCHIVE_PASSWORD" ] && SEVENZ_ARGS+=(-p"${ARCHIVE_PASSWORD}" -mhe=on)

    write_status "packing" "$BASENAME"

    local ERR_LOG="/tmp/7z_last_err.log"
    if 7z a "${SEVENZ_ARGS[@]}" "${TMP_PACK_DIR}/${ARCHIVE_NAME}.7z" "$TARGET" >/dev/null 2>"$ERR_LOG"; then
        shopt -s nullglob
        local PACKED_FILES=("${TMP_PACK_DIR}/${ARCHIVE_NAME}.7z"*)
        shopt -u nullglob
        local VOL_COUNT=${#PACKED_FILES[@]}

        if [ "$VOL_COUNT" -gt 0 ]; then
            write_status "hashing" "$BASENAME"
            generate_manifest "$TMP_PACK_DIR" "$ARCHIVE_NAME"
            mv "${PACKED_FILES[@]}" "${TMP_PACK_DIR}/${ARCHIVE_NAME}.sha256" "$PACKED_DIR/"
            safe_move "$TARGET" "$ORIGINALS_DIR"
            update_stats "OK" "$SRC_SIZE"
            append_history "packer" "$BASENAME" "${ARCHIVE_NAME}.7z" "$VOL_COUNT" "$SRC_SIZE" "OK" ""
        else
            safe_move "$TARGET" "$FAILED_DIR"
            update_stats "ERROR" "0"
            append_history "packer" "$BASENAME" "${ARCHIVE_NAME}.7z" "0" "$SRC_SIZE" "ERROR" "Архив не был создан"
        fi
    else
        local ERR_MSG
        ERR_MSG=$(tail -n 3 "$ERR_LOG" 2>/dev/null | tr '\n' ' ' | cut -c1-200)
        rm -f "${TMP_PACK_DIR}/${ARCHIVE_NAME}.7z"* "${TMP_PACK_DIR}/${ARCHIVE_NAME}.sha256"
        safe_move "$TARGET" "$FAILED_DIR"
        update_stats "ERROR" "0"
        append_history "packer" "$BASENAME" "${ARCHIVE_NAME}.7z" "0" "$SRC_SIZE" "ERROR" "${ERR_MSG:-Ошибка 7z}"
    fi

    write_status "idle" ""
}

run_packer_pass() {
    shopt -s nullglob
    local EXISTING
    for EXISTING in "$WATCH_DIR"/*; do
        load_config
        [ "$APP_MODE" != "packer" ] && break
        process_packer_target "$EXISTING"
    done
    shopt -u nullglob
}

process_unpacker_manifest() {
    local MANIFEST="$1"
    [ ! -f "$MANIFEST" ] && return 0

    local MANIFEST_NAME
    MANIFEST_NAME=$(basename "$MANIFEST")
    local ARCHIVE_BASE="${MANIFEST_NAME%.sha256}"

    # Проверяем наличие всех частей и их ожидаемый размер через Python
    local CHECK_RESULT
    CHECK_RESULT=$(python3 -c '
import json, os, sys

manifest_path = sys.argv[1]
watch_dir = sys.argv[2]

parts = []
part_sizes = {}
with open(manifest_path, "r", encoding="utf-8", errors="replace") as f:
    for raw in f:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# PartSize:"):
            spec = line.split(":", 1)[1].strip()
            if "=" in spec:
                fn, sz = spec.rsplit("=", 1)
                if sz.strip().isdigit():
                    part_sizes[fn.strip()] = int(sz.strip())
            continue
        if line.startswith("#"):
            continue
        # Формат sha256sum: "<hash>  <filename>" или "<hash> *<filename>"
        chunks = line.split(None, 1)
        if len(chunks) == 2:
            fname = chunks[1].lstrip("*").strip()
            parts.append(fname)

if not parts:
    print(json.dumps({"state": "invalid", "parts": []}))
    sys.exit(0)

present = 0
size_mismatch = False
total_bytes = 0
for p in parts:
    fp = os.path.join(watch_dir, p)
    if os.path.isfile(fp):
        present += 1
        actual = os.path.getsize(fp)
        total_bytes += actual
        if p in part_sizes and actual != part_sizes[p]:
            size_mismatch = True

if present < len(parts):
    print(json.dumps({"state": "missing", "present": present, "total": len(parts), "parts": parts}))
elif size_mismatch:
    print(json.dumps({"state": "growing", "present": present, "total": len(parts), "parts": parts}))
else:
    print(json.dumps({
        "state": "ready",
        "present": present,
        "total": len(parts),
        "total_bytes": total_bytes,
        "has_sizes": bool(part_sizes),
        "parts": parts
    }))
' "$MANIFEST" "$WATCH_DIR")

    local STATE
    STATE=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("state",""))' "$CHECK_RESULT")

    if [ "$STATE" = "invalid" ]; then
        safe_move "$MANIFEST" "$FAILED_DIR"
        update_stats "ERROR" "0"
        append_history "unpacker" "$MANIFEST_NAME" "$ARCHIVE_BASE" "0" "0" "ERROR" "Пустой или некорректный файл .sha256"
        return 0
    fi

    if [ "$STATE" = "missing" ] || [ "$STATE" = "growing" ]; then
        local PRESENT TOTAL
        PRESENT=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("present",0))' "$CHECK_RESULT")
        TOTAL=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("total",0))' "$CHECK_RESULT")
        write_status "waiting_parts" "${ARCHIVE_BASE} (${PRESENT}/${TOTAL})"
        return 1
    fi

    local TOTAL TOTAL_BYTES HAS_SIZES FIRST_PART
    TOTAL=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("total",0))' "$CHECK_RESULT")
    TOTAL_BYTES=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("total_bytes",0))' "$CHECK_RESULT")
    HAS_SIZES=$(python3 -c 'import json,sys; print("1" if json.loads(sys.argv[1]).get("has_sizes") else "0")' "$CHECK_RESULT")
    FIRST_PART=$(python3 -c 'import json,sys; p=json.loads(sys.argv[1]).get("parts",[]); print(p[0] if p else "")' "$CHECK_RESULT")

    # Если манифест создан без # PartSize:, делаем короткую проверку стабильности
    if [ "$HAS_SIZES" = "0" ]; then
        sleep 5
    fi

    load_config

    write_status "verifying" "$ARCHIVE_BASE"
    local VERIFY_OK=0
    if (cd "$WATCH_DIR" && sha256sum -c "$MANIFEST_NAME" >/dev/null 2>&1); then
        VERIFY_OK=1
    else
        # Один повтор через 30 секунд на случай паузы при докачке
        write_status "verifying" "${ARCHIVE_BASE} (повторная проверка...)"
        sleep 30
        if [ -f "$MANIFEST" ] && (cd "$WATCH_DIR" && sha256sum -c "$MANIFEST_NAME" >/dev/null 2>&1); then
            VERIFY_OK=1
        fi
    fi

    mapfile -t PART_LIST < <(python3 -c 'import json,sys; print("\n".join(json.loads(sys.argv[1]).get("parts",[])))' "$CHECK_RESULT")

    if [ "$VERIFY_OK" -ne 1 ]; then
        safe_move "$MANIFEST" "$FAILED_DIR"
        local p
        for p in "${PART_LIST[@]}"; do
            [ -e "${WATCH_DIR}/${p}" ] && safe_move "${WATCH_DIR}/${p}" "$FAILED_DIR"
        done
        update_stats "ERROR" "0"
        append_history "unpacker" "$ARCHIVE_BASE" "${ARCHIVE_BASE}.7z" "$TOTAL" "$TOTAL_BYTES" "ERROR" "Не совпала контрольная сумма SHA-256"
        write_status "idle" ""
        return 0
    fi

    local EXTRACT_DIR="${TMP_UNPACK_DIR}/${ARCHIVE_BASE}"
    rm -rf "$EXTRACT_DIR"
    mkdir -p "$EXTRACT_DIR"

    write_status "unpacking" "$ARCHIVE_BASE"

    local SEVENZ_X_ARGS=(-y -o"${EXTRACT_DIR}")
    [ -n "$ARCHIVE_PASSWORD" ] && SEVENZ_X_ARGS+=(-p"${ARCHIVE_PASSWORD}")

    local ERR_LOG="/tmp/7z_unpack_err.log"
    if 7z x "${SEVENZ_X_ARGS[@]}" "${WATCH_DIR}/${FIRST_PART}" >/dev/null 2>"$ERR_LOG"; then
        shopt -s nullglob dotglob
        local EXTRACTED_ITEMS=("$EXTRACT_DIR"/*)
        shopt -u nullglob dotglob

        local LABELS=()
        local item
        for item in "${EXTRACTED_ITEMS[@]}"; do
            LABELS+=("$(basename "$item")")
            safe_move "$item" "$UNPACKED_DIR"
        done
        rm -rf "$EXTRACT_DIR"

        local EXTRACTED_LABEL
        if [ "${#LABELS[@]}" -eq 0 ]; then
            EXTRACTED_LABEL="(пустой архив)"
        elif [ "${#LABELS[@]}" -eq 1 ]; then
            EXTRACTED_LABEL="${LABELS[0]}"
        else
            EXTRACTED_LABEL="${LABELS[0]} (+$((${#LABELS[@]} - 1)))"
        fi

        if [ "$DELETE_AFTER_UNPACK" = "true" ]; then
            rm -f "$MANIFEST"
            local p
            for p in "${PART_LIST[@]}"; do
                rm -f "${WATCH_DIR}/${p}"
            done
        else
            safe_move "$MANIFEST" "$DONE_DIR"
            local p
            for p in "${PART_LIST[@]}"; do
                [ -e "${WATCH_DIR}/${p}" ] && safe_move "${WATCH_DIR}/${p}" "$DONE_DIR"
            done
        fi

        update_stats "OK" "$TOTAL_BYTES"
        append_history "unpacker" "$EXTRACTED_LABEL" "${ARCHIVE_BASE}.7z" "$TOTAL" "$TOTAL_BYTES" "OK" ""
    else
        local ERR_MSG
        ERR_MSG=$(tail -n 3 "$ERR_LOG" 2>/dev/null | tr '\n' ' ' | cut -c1-200)
        rm -rf "$EXTRACT_DIR"
        safe_move "$MANIFEST" "$FAILED_DIR"
        local p
        for p in "${PART_LIST[@]}"; do
            [ -e "${WATCH_DIR}/${p}" ] && safe_move "${WATCH_DIR}/${p}" "$FAILED_DIR"
        done
        update_stats "ERROR" "0"
        append_history "unpacker" "$ARCHIVE_BASE" "${ARCHIVE_BASE}.7z" "$TOTAL" "$TOTAL_BYTES" "ERROR" "${ERR_MSG:-Ошибка распаковки (проверьте пароль)}"
    fi

    write_status "idle" ""
    return 0
}

run_unpacker_pass() {
    shopt -s nullglob
    local MANIFESTS=("$WATCH_DIR"/*.sha256)
    shopt -u nullglob

    local WAITING=0
    local M
    for M in "${MANIFESTS[@]}"; do
        load_config
        [ "$APP_MODE" != "unpacker" ] && break
        if ! process_unpacker_manifest "$M"; then
            WAITING=1
        fi
    done

    if [ "$WAITING" -eq 0 ]; then
        write_status "idle" ""
    fi
}

trap 'write_status "idle" ""' EXIT
write_status "idle" ""

while true; do
    load_config
    if [ "$APP_MODE" = "unpacker" ]; then
        run_unpacker_pass
    else
        run_packer_pass
    fi
    inotifywait -q -t 15 -e close_write,moved_to,create "$WATCH_DIR" >/dev/null 2>&1 || true
done

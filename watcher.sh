#!/bin/bash
DATA_DIR="/data"
WATCH_DIR="${DATA_DIR}/watch"
ORIGINALS_DIR="${DATA_DIR}/originals"
PACKED_DIR="${DATA_DIR}/packed"
FAILED_DIR="${DATA_DIR}/failed"
TMP_DIR="${DATA_DIR}/.tmp_pack"

CONFIG_FILE="/app/settings.env"
STATUS_FILE="/app/status.json"
HISTORY_FILE="/app/history.jsonl"

mkdir -p "$WATCH_DIR" "$ORIGINALS_DIR" "$PACKED_DIR" "$FAILED_DIR" "$TMP_DIR"
rm -rf "${TMP_DIR:?}"/*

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

append_history() {
    local source_name="$1"
    local archive_name="$2"
    local volumes="$3"
    local size_bytes="$4"
    local status="$5"
    local error_msg="$6"
    python3 -c '
import json, sys, time
path = sys.argv[1]
entry = {
    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    "source": sys.argv[2],
    "archive": sys.argv[3],
    "volumes": int(sys.argv[4]) if sys.argv[4].isdigit() else 0,
    "size_bytes": int(sys.argv[5]) if sys.argv[5].isdigit() else 0,
    "status": sys.argv[6],
    "error": sys.argv[7]
}
with open(path, "a", encoding="utf-8") as f:
    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
' "$HISTORY_FILE" "$source_name" "$archive_name" "$volumes" "$size_bytes" "$status" "$error_msg"
}

safe_move() {
    local src="$1"
    local dest_dir="$2"
    local base
    base=$(basename "$src")
    local dest="${dest_dir}/${base}"
    if [ -e "$dest" ]; then
        dest="${dest_dir}/${base}_$(date +'%Y%m%d_%H%M%S')"
    fi
    mv "$src" "$dest"
}

process_target() {
    local TARGET="$1"
    local BASENAME
    BASENAME=$(basename "$TARGET")

    case "$BASENAME" in
        .DS_Store|._*|*.tmp|*.part|.~*|.gitkeep) return ;;
    esac

    sleep 2
    if [ ! -e "$TARGET" ]; then return; fi

    # Загружаем настройки из веб-интерфейса прямо перед архивацией
    unset COMPRESS_LEVEL CPU_THREADS SPLIT_SIZE ARCHIVE_PASSWORD
    [ -f "$CONFIG_FILE" ] && source "$CONFIG_FILE"

    COMPRESS_LEVEL="${COMPRESS_LEVEL:-5}"
    CPU_THREADS="${CPU_THREADS:-1}"
    SPLIT_SIZE="${SPLIT_SIZE-100m}"
    ARCHIVE_PASSWORD="${ARCHIVE_PASSWORD-12345}"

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
    if 7z a "${SEVENZ_ARGS[@]}" "${TMP_DIR}/${ARCHIVE_NAME}.7z" "$TARGET" >/dev/null 2>"$ERR_LOG"; then
        shopt -s nullglob
        local PACKED_FILES=("${TMP_DIR}/${ARCHIVE_NAME}.7z"*)
        shopt -u nullglob
        local VOL_COUNT=${#PACKED_FILES[@]}

        if [ "$VOL_COUNT" -gt 0 ]; then
            mv "${PACKED_FILES[@]}" "$PACKED_DIR/"
            safe_move "$TARGET" "$ORIGINALS_DIR"
            append_history "$BASENAME" "${ARCHIVE_NAME}.7z" "$VOL_COUNT" "$SRC_SIZE" "OK" ""
        else
            safe_move "$TARGET" "$FAILED_DIR"
            append_history "$BASENAME" "${ARCHIVE_NAME}.7z" "0" "$SRC_SIZE" "ERROR" "Архив не был создан"
        fi
    else
        local ERR_MSG
        ERR_MSG=$(tail -n 3 "$ERR_LOG" 2>/dev/null | tr '\n' ' ' | cut -c1-200)
        rm -f "${TMP_DIR}/${ARCHIVE_NAME}.7z"*
        safe_move "$TARGET" "$FAILED_DIR"
        append_history "$BASENAME" "${ARCHIVE_NAME}.7z" "0" "$SRC_SIZE" "ERROR" "${ERR_MSG:-Ошибка 7z}"
    fi

    write_status "idle" ""
}

trap 'write_status "idle" ""' EXIT
write_status "idle" ""

# Дообработка файлов, уже лежащих в /data/watch при старте контейнера
shopt -s nullglob
for EXISTING in "$WATCH_DIR"/*; do
    process_target "$EXISTING"
done
shopt -u nullglob

# Мониторинг новых событий
inotifywait -m -e close_write,moved_to,create --format "%e %w%f" "$WATCH_DIR" | while read -r EVENT TARGET
do
    if [[ "$EVENT" == *"CREATE"* ]] && [ -f "$TARGET" ]; then continue; fi
    process_target "$TARGET"
done

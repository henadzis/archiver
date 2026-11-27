#!/bin/bash
set -e

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${YELLOW}→ Проверка изменений в ${REPO_DIR}...${NC}"

if [ -n "$(git status --porcelain)" ]; then
    MSG="${1:-Update $(date +'%Y-%m-%d %H:%M:%S')}"
    git add -A
    echo -e "${YELLOW}→ Коммит: ${MSG}${NC}"
    git commit -m "$MSG"
else
    echo -e "${GREEN}✓ Локальных незакоммиченных изменений нет.${NC}"
fi

echo -e "${YELLOW}→ Отправка на GitHub (origin main)...${NC}"
if git push -u origin main; then
    echo -e "${GREEN}✓ Изменения успешно отправлены на GitHub!${NC}"
else
    echo -e "${RED}✗ Не удалось отправить на GitHub. Проверьте доступ (токен PAT или SSH-ключ).${NC}"
    exit 1
fi

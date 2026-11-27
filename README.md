# Folder Archiver для CasaOS (Packer & Unpacker)

<p align="center">
  <img src="icon.png" alt="Folder Archiver" width="128" />
</p>

Легковесный Docker-микросервис на базе `alpine:latest` для автоматической **упаковки (Packer)** и **проверки + распаковки (Unpacker)** зашифрованных архивов `.7z` с контрольными суммами SHA-256 и современным веб-интерфейсом.

Режим задаётся переменной окружения `APP_MODE` (`packer` или `unpacker`) на уровне Docker-контейнера, а рабочие папки полностью разнесены — поэтому Packer и Unpacker никогда не конфликтуют, даже если запущены на одном сервере.

## Два готовых контейнера

### 1. Packer (Упаковщик) — `docker-compose.yml` (порт `4444`)
- `APP_MODE=packer`, конфиг в `/DATA/AppData/Archiver-Packer`.
- Рабочие папки внутри `/DATA/watch_folder/packer/`:
  - `watch` — входящие файлы и папки для упаковки.
  - `packed` — готовые архивы `.7z*` и манифесты `.sha256`.
  - `originals` — успешно упакованные исходники.
  - `failed` — файлы, при упаковке которых произошла ошибка.

### 2. Unpacker (Распаковщик) — `docker-compose.unpacker.yml` (порт `4445`)
- `APP_MODE=unpacker`, конфиг в `/DATA/AppData/Archiver-Unpacker`.
- Рабочие папки внутри `/DATA/watch_folder/unpacker/`:
  - `incoming` — входящая папка для скачанных `.7z*` и `.sha256`.
  - `unpacked` — проверенные и распакованные файлы.
  - `done` — отработанные архивы (если опция автоудаления выключена).
  - `failed` — архивы с несовпавшей контрольной суммой или неверным паролем.

## Проверка контрольных сумм вручную

```bash
# Linux
sha256sum -c archive_20261128_001000_a1b2c3d4.sha256

# macOS
shasum -a 256 -c archive_20261128_001000_a1b2c3d4.sha256
```

## Установка в CasaOS

1. На сервере-отправителе импортируйте `docker-compose.yml` (**App Store → Custom Install → Import**), откройте **Archiver Packer** (порт `4444`) и задайте пароль и параметры сжатия.
2. На удалённом сервере-получателе импортируйте `docker-compose.unpacker.yml`, откройте **Archiver Unpacker** (порт `4445`), укажите тот же пароль и выберите, удалять ли архивы после успешной распаковки.

---
type: object
title: "Traducciones"
description: "catálogos gettext de localization/i18n"
cluster: plataforma
universe: live
status: cited
entity: localization/i18n/list.txt
verified: 2026-12-24 @ bdb73d3c
---

# Traducciones

Una plantilla `.pot` y un `.po` por idioma.

## Por qué es así

Solo se extraen los archivos de `list.txt`: un archivo nuevo sin apuntar queda en inglés.

## Forma

- Archivos de donde se extrae: `localization/i18n/list.txt`
- Español: `localization/i18n/es/OrcaSlicer_es.po`

## Conectado con

- **se une a:** [pestanas-ajustes](../gui/pestanas-ajustes.md), [definicion-ajustes](../nucleo/definicion-ajustes.md), [esquema-ajustes](../kobra4-servidor/esquema-ajustes.md)
- **se parece pero no es:** los textos de la [pagina-movil](../kobra4-servidor/pagina-movil.md) y de la app, fuera de gettext

## Si cambias esto

- **Afecta:** cambiar un texto en inglés deja sin traducir todos los idiomas; los nombres de ajustes del móvil salen del `.po` español
- **No afecta:** la página del móvil y la app, escritas ya en español

## Ver

- `localization/i18n/list.txt`
- `localization/i18n/OrcaSlicer.pot`
- `.claude/skills/orca-translations/SKILL.md`

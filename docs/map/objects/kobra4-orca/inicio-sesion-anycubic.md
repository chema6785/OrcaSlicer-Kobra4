---
type: object
title: "Inicio de sesión en Anycubic (`AnycubicLoginDialog`)"
description: "navegador incrustado que recoge el token"
cluster: kobra4-orca
universe: live
status: verified
entity: src/slic3r/GUI/AnycubicLoginDialog.cpp
verified: 2026-12-24 @ bdb73d3c
---

# Inicio de sesión en Anycubic (`AnycubicLoginDialog`)

Abre la web de Anycubic y lee el token que deja en el almacenamiento local.

## Por qué es así

Anycubic pide captcha o segundo factor, así que nunca se entra con usuario y contraseña desde el código. El token va al campo de clave de API del perfil y se guarda en disco solo al guardar el perfil.

## Forma

- Diálogo: `src/slic3r/GUI/AnycubicLoginDialog.cpp:28` (`AnycubicLoginDialog::AnycubicLoginDialog(`)
- Recepción: `src/slic3r/GUI/AnycubicLoginDialog.cpp:57` (`void AnycubicLoginDialog::on_script_message(`)
- Quién lo abre: `src/slic3r/GUI/PhysicalPrinterDialog.cpp:394` (`AnycubicLoginDialog dlg(this);`)

## Conectado con

- **se une a:** [nube-anycubic-cpp](nube-anycubic-cpp.md) (comprueba el token), [puente-orca-cpp](puente-orca-cpp.md) (`share_token` al conectar)
- **se parece pero no es:** el inicio de sesión de Bambu o de Orca Cloud

## Si cambias esto

- **Afecta:** iniciar sesión aquí caduca el token del servidor y de otros Orca; el puente se lo pasa al servidor
- **No afecta:** los perfiles de otras impresoras

## Ver

- `src/slic3r/GUI/AnycubicLoginDialog.cpp`
- `src/slic3r/GUI/PhysicalPrinterDialog.cpp`

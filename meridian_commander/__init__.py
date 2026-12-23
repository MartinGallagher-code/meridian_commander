# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Meridian Commander -- a Midnight Commander style terminal file manager.

Two panes, local and networked (SFTP/SSH/FTP) browsing, cross-location copy/move,
bidirectional directory synchronization, a file viewer and a file editor.
"""

from __future__ import annotations

__version__ = "2.0.3"

from .app import main

__all__ = ["main", "__version__"]

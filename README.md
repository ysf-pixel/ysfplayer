# Y.S.F Player 🎵

A premium, terminal-based MP3 player with a Spotify-inspired UI, high-resolution album art rendering, and advanced playback features.

![Y.S.F Player Screenshot](https://via.placeholder.com/800x400?text=Y.S.F+Player+UI)

## ✨ Features

- **Terminal UI**: A beautiful, split-pane interface with a playlist and "Now Playing" view.
- **High-Res Album Art**: Displays embedded album art directly in the terminal using high-quality ANSI half-block rendering (pixel-perfect scaling).
- **Audio Visualizer**: Real-time visualizer that reacts to playback state.
- **Playback Control**: Play, pause, stop, next, previous, and volume control.
- **Playlist Management**:
  - 📂 Load songs from any directory
  - 🔀 Shuffle mode with history tracking
  - 🔁 Repeat modes (One, All, None)
  - 🔢 Sort by Name, Artist, or Duration
  - 📝 Queue system
- **Favorites**: Mark songs as favorites (★) for quick recognition.
- **Themes**: Switch between Green, Blue, Purple, and Amber color themes.
- **Metadata**: Displays Title, Artist, Album, and Play Counts.
- **Responsiveness**: Adapts to terminal resize events.

## 🛠️ Installation

### Prerequisites

- Python 3.6+
- A terminal with True Color (24-bit) support (e.g., VS Code, Windows Terminal, iTerm2, Alacritty).

### Dependencies

Install the required Python libraries:

```bash
pip install pygame mutagen pillow
```

## 🚀 Usage

Run the player from your terminal:

```bash
python3 mp3.py
```

By default, it loads MP3 files from the current directory. You can load a different directory by pressing `L` inside the player.

## ⌨️ Keyboard Shortcuts

| Key | Action |
| :--- | :--- |
| **Playback** | |
| `Space` | Play / Pause |
| `S` | Stop |
| `N` | Next Song |
| `P` | Previous Song |
| `↑` / `↓` | Volume Up / Down |
| `1`-`9` | Jump to song index (1-9) |
| **Features** | |
| `H` | Toggle Shuffle 🔀 |
| `R` | Cycle Repeat Mode (None/One/All) 🔁 |
| `F` | Toggle Favorite ★ |
| `A` | Add current song to Queue |
| `C` | Clear Queue |
| **Interface** | |
| `O` | Cycle Sort Mode (Name/Artist/Duration) |
| `T` | Cycle Theme (Green/Blue/Purple/Amber) 🎨 |
| `L` | Load Directory |
| `?` | Show Help Screen |
| `Q` | Quit |

## 🔧 Configuration

The player automatically creates and maintains the following files in its directory:
- `.ysf_favorites.json`: Stores your favorite songs.
- `.ysf_playcounts.json`: Tracks how many times you've played each song.

## 📝 License

Open source. Feel free to modify and distribute.

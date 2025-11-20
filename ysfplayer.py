import os
import sys
import time
import threading
import random
import io
import signal
import json
from pathlib import Path
from datetime import datetime

try:
    import pygame
    from mutagen.mp3 import MP3
    from mutagen.id3 import ID3, APIC
    from PIL import Image
except ImportError:
    print("Error: Required libraries not installed. Run: pip install pygame mutagen pillow")
    sys.exit(1)

class Colors:
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    PURPLE = "\033[95m"
    AMBER = "\033[93m"
    WHITE = "\033[97m"
    GREY = "\033[90m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    BG_GREEN = "\033[42m"
    BG_BLACK = "\033[40m"

THEMES = {
    'green': {'primary': Colors.GREEN, 'accent': Colors.WHITE, 'name': 'Green'},
    'blue': {'primary': Colors.BLUE, 'accent': Colors.CYAN, 'name': 'Blue'},
    'purple': {'primary': Colors.PURPLE, 'accent': Colors.WHITE, 'name': 'Purple'},
    'amber': {'primary': Colors.AMBER, 'accent': Colors.WHITE, 'name': 'Amber'}
}

class YSFPlayer:
    def __init__(self):
        pygame.mixer.init()
        self.playlist = []
        self.current_index = 0
        self.is_playing = False
        self.is_paused = False
        self.volume = 0.7
        self.running = True
        self.total_duration = 0
        self.current_art_cache = None
        self.last_song_path = None
        
        # New features
        self.shuffle_mode = False
        self.repeat_mode = 'none'  # 'none', 'one', 'all'
        self.shuffle_history = []
        self.favorites = self.load_favorites()
        self.queue = []
        self.theme = 'green'
        self.sort_mode = 'name'  # 'name', 'artist', 'duration'
        self.show_help = False
        self.notification = None
        self.notification_time = 0
        self.play_counts = self.load_play_counts()
        
        pygame.mixer.music.set_volume(self.volume)
        
        # State tracking for partial updates
        self.last_drawn_song = -1
        self.last_volume = self.volume
        self.needs_full_redraw = True
        self.progress_line = 0
        self.visualizer_line = 0
        self.controls_line = 0
        
        # Terminal size tracking for resize detection
        self.last_term_width = 0
        self.last_term_height = 0
        
        # Setup resize handler (Unix only)
        if os.name != 'nt':
            signal.signal(signal.SIGWINCH, self._handle_resize)
        
        # Initial clear
        os.system('cls' if os.name == 'nt' else 'clear')
        # Hide cursor for smoother rendering
        print("\033[?25l", end="", flush=True)
        
    def get_theme_color(self):
        return THEMES[self.theme]['primary']
    
    def get_accent_color(self):
        return THEMES[self.theme]['accent']
    
    def load_favorites(self):
        """Load favorites from file"""
        try:
            with open('.ysf_favorites.json', 'r') as f:
                return set(json.load(f))
        except:
            return set()
    
    def save_favorites(self):
        """Save favorites to file"""
        try:
            with open('.ysf_favorites.json', 'w') as f:
                json.dump(list(self.favorites), f)
        except:
            pass
    
    def load_play_counts(self):
        """Load play counts from file"""
        try:
            with open('.ysf_playcounts.json', 'r') as f:
                return json.load(f)
        except:
            return {}
    
    def save_play_counts(self):
        """Save play counts to file"""
        try:
            with open('.ysf_playcounts.json', 'w') as f:
                json.dump(self.play_counts, f)
        except:
            pass
    
    def increment_play_count(self, song_path):
        """Increment play count for a song"""
        self.play_counts[song_path] = self.play_counts.get(song_path, 0) + 1
        self.save_play_counts()
    
    def toggle_favorite(self):
        """Toggle favorite status of current song"""
        if self.playlist and 0 <= self.current_index < len(self.playlist):
            song_path = self.playlist[self.current_index]
            if song_path in self.favorites:
                self.favorites.remove(song_path)
                self.show_notification("Removed from favorites ★")
            else:
                self.favorites.add(song_path)
                self.show_notification("Added to favorites ★")
            self.save_favorites()
            self.needs_full_redraw = True
    
    def show_notification(self, message):
        """Show a temporary notification"""
        self.notification = message
        self.notification_time = time.time()
    
    def cycle_theme(self):
        """Cycle through available themes"""
        themes = list(THEMES.keys())
        current_idx = themes.index(self.theme)
        self.theme = themes[(current_idx + 1) % len(themes)]
        self.show_notification(f"Theme: {THEMES[self.theme]['name']}")
        self.needs_full_redraw = True
    
    def cycle_repeat_mode(self):
        """Cycle through repeat modes"""
        modes = ['none', 'one', 'all']
        current_idx = modes.index(self.repeat_mode)
        self.repeat_mode = modes[(current_idx + 1) % len(modes)]
        
        icons = {'none': 'No Repeat', 'one': '🔂 Repeat One', 'all': '🔁 Repeat All'}
        self.show_notification(icons[self.repeat_mode])
        self.needs_full_redraw = True
    
    def toggle_shuffle(self):
        """Toggle shuffle mode"""
        self.shuffle_mode = not self.shuffle_mode
        if self.shuffle_mode:
            self.show_notification("🔀 Shuffle ON")
        else:
            self.show_notification("🔀 Shuffle OFF")
            self.shuffle_history.clear()
        self.needs_full_redraw = True
    
    def cycle_sort_mode(self):
        """Cycle through sort modes"""
        modes = ['name', 'artist', 'duration']
        current_idx = modes.index(self.sort_mode)
        self.sort_mode = modes[(current_idx + 1) % len(modes)]
        
        self.sort_playlist()
        self.show_notification(f"Sort: {self.sort_mode.title()}")
        self.needs_full_redraw = True
    
    def sort_playlist(self):
        """Sort playlist based on current sort mode"""
        if not self.playlist:
            return
        
        current_song = self.playlist[self.current_index] if 0 <= self.current_index < len(self.playlist) else None
        
        if self.sort_mode == 'name':
            self.playlist.sort(key=lambda x: Path(x).stem.lower())
        elif self.sort_mode == 'artist':
            def get_artist(path):
                try:
                    audio = ID3(path)
                    if 'TPE1' in audio:
                        return str(audio['TPE1'].text[0]).lower()
                except:
                    pass
                return 'unknown'
            self.playlist.sort(key=get_artist)
        elif self.sort_mode == 'duration':
            def get_duration(path):
                try:
                    audio = MP3(path)
                    return audio.info.length
                except:
                    return 0
            self.playlist.sort(key=get_duration, reverse=True)
        
        # Find current song in sorted list
        if current_song:
            try:
                self.current_index = self.playlist.index(current_song)
            except:
                self.current_index = 0
    
    def add_to_queue(self, index):
        """Add a song to the queue"""
        if 0 <= index < len(self.playlist):
            self.queue.append(self.playlist[index])
            song_name = Path(self.playlist[index]).stem
            self.show_notification(f"Added to queue: {song_name[:30]}")
            self.needs_full_redraw = True
        
    def clear_screen(self):
        # Move cursor to top-left without clearing buffer to prevent flickering
        print("\033[H", end="")
    
    def full_clear_screen(self):
        """Fully clear the screen and scrollback buffer"""
        # Clear entire screen and scrollback
        print("\033[2J\033[3J\033[H", end="", flush=True)

    def get_terminal_size(self):
        return os.get_terminal_size()
    
    def _handle_resize(self, signum, frame):
        """Signal handler for terminal resize (SIGWINCH)"""
        # Force full redraw on resize
        self.needs_full_redraw = True
        # Clear any stale content from the screen
        self.full_clear_screen()

    def load_songs(self, directory="."):
        """Load all MP3 files from directory"""
        path = Path(directory)
        self.playlist = sorted([str(f) for f in path.glob("*.mp3")])
        if not self.playlist:
            self.playlist = sorted([str(f) for f in path.glob("**/*.mp3")])
        self.sort_playlist()
        return len(self.playlist)

    def strip_ansi(self, text):
        import re
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        return ansi_escape.sub('', text)

    def len_visible(self, text):
        return len(self.strip_ansi(text))

    def pad_str(self, text, width, align='left', fillchar=' '):
        visible = self.len_visible(text)
        padding = max(0, width - visible)
        if align == 'left':
            return text + (fillchar * padding)
        elif align == 'right':
            return (fillchar * padding) + text
        else: # center
            left = padding // 2
            right = padding - left
            return (fillchar * left) + text + (fillchar * right)

    def get_album_art_ansi(self, mp3_path, width=32, height=16):
        """Extract album art and convert to ANSI half-block characters"""
        if mp3_path == self.last_song_path and self.current_art_cache:
            return self.current_art_cache

        self.last_song_path = mp3_path
        art_lines = []
        
        # Target dimensions for high quality
        target_w = 300
        target_h = 300
        
        img_data = None
        
        # Try multiple methods to extract album art
        try:
            # Method 1: Try ID3 tags
            try:
                from mutagen.id3 import ID3, APIC
                audio = ID3(mp3_path)
                for key in audio.keys():
                    if key.startswith('APIC'):
                        img_data = audio[key].data
                        break
            except:
                pass
            
            # Method 2: Try mutagen.File
            if not img_data:
                from mutagen import File
                audio = File(mp3_path)
                if audio and hasattr(audio, 'tags'):
                    for key in ['APIC:', 'covr', 'metadata_block_picture']:
                        if key in audio.tags:
                            tag = audio.tags[key]
                            if hasattr(tag, 'data'):
                                img_data = tag.data
                            elif isinstance(tag, list) and len(tag) > 0:
                                img_data = bytes(tag[0])
                            break
            
            if img_data:
                img = Image.open(io.BytesIO(img_data))
                img = img.resize((target_w, target_h), Image.LANCZOS)
                img = img.convert('RGB')
                pixels = img.load()
                
                output_w = 32
                output_h = 16
                
                pixels_per_char_x = target_w / output_w
                pixels_per_char_y = target_h / (output_h * 2)
                
                for char_y in range(output_h):
                    line = ""
                    for char_x in range(output_w):
                        x_start = int(char_x * pixels_per_char_x)
                        x_end = int((char_x + 1) * pixels_per_char_x)
                        y_top_start = int(char_y * 2 * pixels_per_char_y)
                        y_top_end = int((char_y * 2 + 1) * pixels_per_char_y)
                        
                        r1_sum = g1_sum = b1_sum = count1 = 0
                        for py in range(y_top_start, min(y_top_end, target_h)):
                            for px in range(x_start, min(x_end, target_w)):
                                r, g, b = pixels[px, py]
                                r1_sum += r
                                g1_sum += g
                                b1_sum += b
                                count1 += 1
                        
                        if count1 > 0:
                            r1, g1, b1 = r1_sum // count1, g1_sum // count1, b1_sum // count1
                        else:
                            r1, g1, b1 = 0, 0, 0
                        
                        y_bot_start = int((char_y * 2 + 1) * pixels_per_char_y)
                        y_bot_end = int((char_y * 2 + 2) * pixels_per_char_y)
                        
                        r2_sum = g2_sum = b2_sum = count2 = 0
                        for py in range(y_bot_start, min(y_bot_end, target_h)):
                            for px in range(x_start, min(x_end, target_w)):
                                r, g, b = pixels[px, py]
                                r2_sum += r
                                g2_sum += g
                                b2_sum += b
                                count2 += 1
                        
                        if count2 > 0:
                            r2, g2, b2 = r2_sum // count2, g2_sum // count2, b2_sum // count2
                        else:
                            r2, g2, b2 = 0, 0, 0
                            
                        line += f"\033[38;2;{r1};{g1};{b1}m\033[48;2;{r2};{g2};{b2}m▀\033[0m"
                    art_lines.append(line)
            else:
                raise Exception("No album art found")
                
        except Exception as e:
            # Fallback logo with gradient (FIXED)
            target_w = 32
            target_h = 32
            
            for y in range(0, target_h, 2):
                line = ""
                for x in range(target_w):
                    g1 = int(50 + (y / target_h) * 100)
                    g2 = int(50 + ((y+1) / target_h) * 100)
                    
                    cx, cy = target_w // 2, target_h // 2
                    
                    is_note1 = False
                    if (x == cx and cy-8 < y < cy+8) or \
                       (x == cx+1 and cy-8 < y < cy+8) or \
                       (cx < x < cx+8 and y == cy-8) or \
                       (cx-4 < x < cx+4 and cy+4 < y < cy+8):
                        is_note1 = True
                        
                    is_note2 = False
                    y2 = y + 1
                    if (x == cx and cy-8 < y2 < cy+8) or \
                       (x == cx+1 and cy-8 < y2 < cy+8) or \
                       (cx < x < cx+8 and y2 == cy-8) or \
                       (cx-4 < x < cx+4 and cy+4 < y2 < cy+8):
                        is_note2 = True
                    
                    if is_note1:
                        c1 = (255, 255, 255)
                    else:
                        c1 = (0, g1, 0)
                        
                    if is_note2:
                        c2 = (255, 255, 255)
                    else:
                        c2 = (0, g2, 0)
                        
                    line += f"\033[38;2;{c1[0]};{c1[1]};{c1[2]}m\033[48;2;{c2[0]};{c2[1]};{c2[2]}m▀\033[0m"
                art_lines.append(line)
        
        self.current_art_cache = art_lines
        return art_lines

    def goto_line(self, line, col=1):
        """Move cursor to specific line and column"""
        print(f"\033[{line};{col}H", end="", flush=True)
    
    def draw_help_screen(self):
        """Draw help overlay"""
        term_width = self.get_terminal_size().columns
        term_height = self.get_terminal_size().lines
        
        # Semi-transparent overlay effect
        help_lines = [
            "",
            "╔════════════════ KEYBOARD SHORTCUTS ════════════════╗",
            "║                                                    ║",
            "║  PLAYBACK                 PLAYLIST                ║",
            "║  ─────────                ─────────                ║",
            "║  Space  Play/Pause        N  Next song             ║",
            "║  S      Stop              P  Previous song         ║",
            "║  ↑/↓    Volume            1-9  Jump to song       ║",
            "║                                                    ║",
            "║  MODES                    FEATURES                ║",
            "║  ─────────                ─────────                ║",
            "║  H      Shuffle           F  Favorite song         ║",
            "║  R      Repeat mode       A  Add to queue          ║",
            "║  O      Sort mode         C  Clear queue           ║",
            "║  T      Theme             L  Load directory        ║",
            "║                                                    ║",
            "║  ?      Show this help    Q  Quit                  ║",
            "║                                                    ║",
            "╚════════════════════════════════════════════════════╝",
            "",
            f"{Colors.DIM}Press any key to close{Colors.RESET}",
        ]
        
        start_y = (term_height - len(help_lines)) // 2
        for i, line in enumerate(help_lines):
            self.goto_line(start_y + i, (term_width - 56) // 2)
            print(line, end="", flush=True)
    
    def draw_static_ui(self):
        """Draw the entire static UI (called on song change)"""
        term_width = self.get_terminal_size().columns
        term_height = self.get_terminal_size().lines
        
        MIN_WIDTH = 80
        MIN_HEIGHT = 25
        
        if term_width < MIN_WIDTH or term_height < MIN_HEIGHT:
            self.clear_screen()
            msg = "Terminal too small (min 80x25)"
            print(f"\n" * (term_height // 2 - 1))
            print(msg.center(term_width))
            return

        primary = self.get_theme_color()
        accent = self.get_accent_color()
        
        # Header with box
        current_time = time.strftime('%I:%M %p')
        theme_name = THEMES[self.theme]['name']
        header_content = f" Y.S.F PLAYER - {theme_name}{' ' * (term_width - 24 - len(current_time) - len(theme_name))}{current_time} "
        print(f" ┌{'─' * (term_width - 2)}┐")
        print(f" │{Colors.BG_GREEN}{Colors.WHITE}{Colors.BOLD}{header_content}{Colors.RESET}│")
        print(f" └{'─' * (term_width - 2)}┘")
        
        # Calculate split
        left_width = int(term_width * 0.35)
        right_width = term_width - left_width - 5
        
        header_height = 3
        section_header_height = 3
        footer_height = 6
        available_height = max(5, term_height - header_height - section_header_height - footer_height)
        
        # Section Headers with mode indicators
        playlist_count = f"({self.current_index + 1}/{len(self.playlist)})" if self.playlist else "(0/0)"
        
        mode_icons = []
        if self.shuffle_mode:
            mode_icons.append("🔀")
        if self.repeat_mode == 'one':
            mode_icons.append("🔂")
        elif self.repeat_mode == 'all':
            mode_icons.append("🔁")
        mode_str = " ".join(mode_icons)
        
        playlist_header = f"   PLAYLIST {playlist_count} {mode_str}"
        now_playing_header = "NOW PLAYING"
        
        if self.queue:
            now_playing_header += f" • Queue: {len(self.queue)}"
        
        print()
        left_header = self.pad_str(playlist_header, left_width + 3)
        right_header = self.pad_str(f"  {now_playing_header}", right_width)
        print(f"{left_header}      {right_header}")
        
        left_underline = f"  {'─' * min(len(self.strip_ansi(playlist_header)), left_width)}"
        right_underline = f"  {'─' * min(len(now_playing_header) + 2, right_width)}"
        print(f"{self.pad_str(left_underline, left_width + 3)}      {right_underline}")
        
        # Prepare Playlist Lines
        playlist_lines = []
        half_height = available_height // 2
        start = max(0, self.current_index - half_height)
        end = min(len(self.playlist), start + available_height)
        
        if end - start < available_height:
            start = max(0, end - available_height)
        
        for i in range(start, end):
            song_name = Path(self.playlist[i]).stem
            max_len = left_width - 10
            if len(song_name) > max_len:
                song_name = song_name[:max_len-3] + "..."
            
            # Check if favorited
            fav_icon = "★" if self.playlist[i] in self.favorites else " "
            
            if i == self.current_index:
                line = f" {primary}►{fav_icon}{i+1:2d}. {song_name}{Colors.RESET}"
            else:
                line = f" {Colors.GREY} {fav_icon}{i+1:2d}. {song_name}{Colors.RESET}"
            
            playlist_lines.append(self.pad_str(line, left_width + 3))

        # Prepare Now Playing Lines
        now_playing_lines = []
        if self.playlist and 0 <= self.current_index < len(self.playlist):
            current_song_path = self.playlist[self.current_index]
            song_title = Path(current_song_path).stem
            
            # Get metadata
            artist = "Unknown Artist"
            album = "Unknown Album"
            try:
                audio = ID3(current_song_path)
                if 'TPE1' in audio:
                    artist = str(audio['TPE1'].text[0])
                if 'TALB' in audio:
                    album = str(audio['TALB'].text[0])
            except:
                pass
            
            # Album Art
            art = self.get_album_art_ansi(current_song_path)
            for line in art:
                now_playing_lines.append(f"  {line}")
            
            now_playing_lines.append("")
            now_playing_lines.append(f"  {Colors.BOLD}Title:{Colors.RESET} {song_title[:right_width-10]}")
            now_playing_lines.append(f"  {Colors.BOLD}Artist:{Colors.RESET} {artist[:right_width-10]}")
            now_playing_lines.append(f"  {Colors.BOLD}Album:{Colors.RESET} {album[:right_width-10]}")
            
            # Play count
            play_count = self.play_counts.get(current_song_path, 0)
            now_playing_lines.append(f"  {Colors.DIM}Plays: {play_count}{Colors.RESET}")
            
            now_playing_lines.append("")
            now_playing_lines.append(f"  {Colors.DIM}Visualizer:{Colors.RESET}")
            
            base_line = header_height + section_header_height + len(art) + 7
            self.visualizer_line = base_line
            
            # Visualizer
            vis_chars = " ▂▃▅▆▇█"
            vis_line = "  "
            for _ in range(min(60, right_width - 4)):
                if self.is_playing and not self.is_paused:
                    vis_line += f"{primary}{random.choice(vis_chars)}{Colors.RESET}"
                else:
                    vis_line += f"{Colors.GREY}▂{Colors.RESET}"
            now_playing_lines.append(vis_line)
        else:
            now_playing_lines.append(f"  {Colors.GREY}No song loaded{Colors.RESET}")

        # Combine and Print
        for i in range(available_height):
            left = playlist_lines[i] if i < len(playlist_lines) else " " * (left_width + 3)
            right = now_playing_lines[i] if i < len(now_playing_lines) else ""
            print(f"{left}      {right}")

        # Footer
        print()
        print(f" {'─' * (term_width - 1)}")
        
        self.progress_line = header_height + section_header_height + available_height + 3
        self.controls_line = self.progress_line + 2
        
        # Placeholder progress bar
        bar_width = term_width - 16
        empty_bar = f"{Colors.GREY}{'─' * bar_width}{Colors.RESET}"
        print(f"   00:00  {empty_bar}  00:00")
        
        # Controls with notification
        print()
        vol_pct = int(self.volume * 100)
        vol_bars = int((self.volume * 5))
        vol_display = f"{'▂▃▅▆▇'[:vol_bars]}"
        
        controls = f"   {Colors.WHITE}⮜ [P]    ⯀ [SPC]    ⮞ [N]    ⏹ [S]        🔊 {primary}{vol_display}{Colors.RESET} {vol_pct}%  {Colors.DIM}[?] Help{Colors.RESET}"
        
        # Show notification if active
        if self.notification and (time.time() - self.notification_time) < 3:
            notification_display = f"  {accent}• {self.notification}{Colors.RESET}"
            print(f"{controls}{notification_display}")
        else:
            print(controls)
        
        print(f" {'─' * (term_width - 1)}")
    
    def update_dynamic_ui(self):
        """Update only dynamic elements (progress, visualizer, volume)"""
        term_width = self.get_terminal_size().columns
        term_height = self.get_terminal_size().lines
        
        if term_width < 80 or term_height < 25:
            return
        
        primary = self.get_theme_color()
        
        # Update progress bar
        if self.is_playing and self.total_duration > 0:
            try:
                current = pygame.mixer.music.get_pos() / 1000
                pct = min(1.0, current / self.total_duration)
            except:
                current = 0
                pct = 0
        else:
            current = 0
            pct = 0
        
        bar_width = term_width - 16
        filled = int(bar_width * pct)
        bar = f"{primary}{'━' * filled}{Colors.WHITE}◆{Colors.GREY}{'─' * (bar_width - filled)}{Colors.RESET}"
        
        curr_str = time.strftime('%M:%S', time.gmtime(current))
        total_str = time.strftime('%M:%S', time.gmtime(self.total_duration))
        
        self.goto_line(self.progress_line)
        print(f"   {curr_str}  {bar}  {total_str}   ", end="", flush=True)
        
        # Update visualizer if playing
        if self.visualizer_line > 0:
            right_width = term_width - int(term_width * 0.35) - 5
            vis_chars = " ▂▃▅▆▇█"
            vis_line = "  "
            for _ in range(min(60, right_width - 4)):
                if self.is_playing and not self.is_paused:
                    vis_line += f"{primary}{random.choice(vis_chars)}{Colors.RESET}"
                else:
                    vis_line += f"{Colors.GREY}▂{Colors.RESET}"
            
            left_offset = int(term_width * 0.35) + 9
            self.goto_line(self.visualizer_line, left_offset)
            print(vis_line, end="", flush=True)
        
        # Update volume if changed
        if abs(self.volume - self.last_volume) > 0.01:
            vol_pct = int(self.volume * 100)
            vol_bars = int((self.volume * 5))
            vol_display = f"{'▂▃▅▆▇'[:vol_bars]}"
            
            self.goto_line(self.controls_line, 60)
            print(f"🔊 {primary}{vol_display}{Colors.RESET} {vol_pct}% {Colors.RESET}    ", end="", flush=True)
            self.last_volume = self.volume
    
    def draw_ui(self):
        """Main UI drawing method - decides between full and partial refresh"""
        if self.show_help:
            self.draw_help_screen()
            return
        
        # Check if we need a full redraw
        if self.needs_full_redraw or self.last_drawn_song != self.current_index:
            self.full_clear_screen()
            self.draw_static_ui()
            self.last_drawn_song = self.current_index
            self.needs_full_redraw = False
        else:
            self.update_dynamic_ui()

    def play(self):
        """Play current song"""
        if self.playlist and 0 <= self.current_index < len(self.playlist):
            try:
                song_path = self.playlist[self.current_index]
                pygame.mixer.music.load(song_path)
                
                # Get song duration
                try:
                    audio = MP3(song_path)
                    self.total_duration = audio.info.length
                except:
                    self.total_duration = 0
                
                # Increment play count
                self.increment_play_count(song_path)
                    
                pygame.mixer.music.play()
                self.is_playing = True
                self.is_paused = False
            except Exception as e:
                self.show_notification(f"Error: {str(e)[:40]}")
    
    def pause(self):
        """Toggle pause"""
        if self.is_playing:
            if self.is_paused:
                pygame.mixer.music.unpause()
                self.is_paused = False
            else:
                pygame.mixer.music.pause()
                self.is_paused = True
    
    def stop(self):
        """Stop playback"""
        pygame.mixer.music.stop()
        self.is_playing = False
        self.is_paused = False
    
    def next_song(self):
        """Play next song (with queue, shuffle, and repeat support)"""
        if not self.playlist:
            return
        
        # Check queue first
        if self.queue:
            next_song = self.queue.pop(0)
            try:
                self.current_index = self.playlist.index(next_song)
            except ValueError:
                # Song not in playlist anymore, skip
                return self.next_song()
            self.play()
            return
        
        # Check repeat mode
        if self.repeat_mode == 'one':
            self.play()
            return
        
        # Shuffle mode
        if self.shuffle_mode:
            available = [i for i in range(len(self.playlist)) 
                        if i not in self.shuffle_history[-5:]]
            if not available:
                self.shuffle_history.clear()
                available = list(range(len(self.playlist)))
            if self.current_index in available:
                available.remove(self.current_index)
            if available:
                self.current_index = random.choice(available)
                self.shuffle_history.append(self.current_index)
        else:
            self.current_index = (self.current_index + 1) % len(self.playlist)
        
        # If at end and repeat all is off, stop
        if self.repeat_mode != 'all' and self.current_index == 0 and not self.shuffle_mode:
            if self.is_playing:
                self.stop()
                return
        
        self.play()
    
    def prev_song(self):
        """Play previous song"""
        if self.playlist:
            self.current_index = (self.current_index - 1) % len(self.playlist)
            self.play()
    
    def set_volume(self, delta):
        """Adjust volume"""
        self.volume = max(0.0, min(1.0, self.volume + delta))
        pygame.mixer.music.set_volume(self.volume)
    
    def get_input(self):
        """Get user input (non-blocking)"""
        if os.name == 'nt':
            import msvcrt
            if msvcrt.kbhit():
                return msvcrt.getch().decode('utf-8').lower()
        else:
            import select
            if select.select([sys.stdin], [], [], 0)[0]:
                return sys.stdin.read(1).lower()
        return None
    
    def run(self):
        """Main loop"""
        # Load songs from current directory
        count = self.load_songs()
        
        if count == 0:
            print(f"\n{Colors.RED}No MP3 files found in current directory!{Colors.RESET}")
            print(f"{Colors.WHITE}Press 'L' to load from another directory or 'Q' to quit.{Colors.RESET}\n")
        
        # Set terminal to raw mode on Unix
        if os.name != 'nt':
            import tty
            old_settings = tty.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())
        
        try:
            while self.running:
                self.draw_ui()
                time.sleep(0.1)
                
                # Check if song ended
                if self.is_playing and not pygame.mixer.music.get_busy() and not self.is_paused:
                    self.next_song()
                
                key = self.get_input()
                if key:
                    # Close help screen
                    if self.show_help:
                        self.show_help = False
                        self.needs_full_redraw = True
                        continue
                    
                    if key == ' ':
                        if not self.is_playing:
                            self.play()
                        else:
                            self.pause()
                    elif key == 'n':
                        self.next_song()
                    elif key == 'p':
                        self.prev_song()
                    elif key == 's':
                        self.stop()
                    elif key == 'q':
                        self.running = False
                    elif key == 'h':
                        self.toggle_shuffle()
                    elif key == 'r':
                        self.cycle_repeat_mode()
                    elif key == 'f':
                        self.toggle_favorite()
                    elif key == 't':
                        self.cycle_theme()
                    elif key == 'o':
                        self.cycle_sort_mode()
                    elif key == 'c':
                        self.queue.clear()
                        self.show_notification("Queue cleared")
                        self.needs_full_redraw = True
                    elif key == '?':
                        self.show_help = True
                        self.full_clear_screen()
                    elif key == '\x1b':  # Arrow keys
                        next_key = self.get_input()
                        if next_key == '[':
                            arrow = self.get_input()
                            if arrow == 'a':  # Up
                                self.set_volume(0.1)
                            elif arrow == 'b':  # Down
                                self.set_volume(-0.1)
                    elif key.isdigit() and int(key) > 0:
                        idx = int(key) - 1
                        if 0 <= idx < len(self.playlist):
                            self.current_index = idx
                            self.play()
                    elif key == 'a':
                        # Add current song to queue
                        if self.playlist and 0 <= self.current_index < len(self.playlist):
                            next_idx = (self.current_index + 1) % len(self.playlist)
                            self.add_to_queue(next_idx)
                    elif key == 'l':
                        self.clear_screen()
                        # Show cursor for input
                        print("\033[?25h", end="", flush=True)
                        print("Enter directory path (or press Enter for current):")
                        if os.name != 'nt':
                            import termios
                            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
                        path = input("> ").strip() or "."
                        if os.name != 'nt':
                            tty.setcbreak(sys.stdin.fileno())
                        
                        new_count = self.load_songs(path)
                        if new_count > 0:
                            self.current_index = 0
                            self.show_notification(f"Loaded {new_count} songs")
                        else:
                            self.show_notification("No MP3 files found")
                        
                        # Hide cursor again
                        print("\033[?25l", end="", flush=True)
                        self.needs_full_redraw = True
        finally:
            # Show cursor before exit
            print("\033[?25h", end="", flush=True)
            if os.name != 'nt':
                import termios
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
            pygame.mixer.quit()
            self.clear_screen()
            print(f"\n{Colors.GREEN}  Thanks for using Y.S.F PLAYER! 🎵 {Colors.RESET}\n")

if __name__ == "__main__":
    player = YSFPlayer()
    player.run()

"""Race rules: game state, countdown, lap timer and best time.

Pure logic (no drawing or input), so an RL environment can drive it too.

States:
    menu      -> waiting on the title screen
    countdown -> 3, 2, 1 ... car is held still
    racing    -> timer running until the car completes the lap
    finished  -> lap done, result shown
"""
MENU, COUNTDOWN, RACING, FINISHED = "menu", "countdown", "racing", "finished"

COUNTDOWN_SECONDS = 3.0
GO_FLASH_SECONDS = 0.8
BEST_TIME_FILE = "best_time.txt"


class Race:
    def __init__(self, track, laps=1, best_time_file=BEST_TIME_FILE):
        self.track = track
        self.laps = laps
        self.best_time_file = best_time_file
        self.best_time = self._load_best()
        self.state = MENU
        self._reset_counters()

    def _reset_counters(self):
        self.countdown = COUNTDOWN_SECONDS
        self.go_flash = 0.0
        self.time = 0.0
        self.final_time = None
        self.new_best = False
        # Net forward crossings of the finish line. The car starts just past
        # the line, so it reaches `laps` only after driving all the way round.
        # Reversing back over the line counts -1, so it can't be cheated by
        # rocking back and forth across it.
        self.crossings = 0

    # -- control ---------------------------------------------------------------
    def start(self):
        """Begin a new race (from the menu, or as a restart)."""
        self._reset_counters()
        self.state = COUNTDOWN

    def to_menu(self):
        self._reset_counters()
        self.state = MENU

    @property
    def car_can_drive(self):
        return self.state == RACING

    @property
    def current_lap(self):
        return min(max(self.crossings, 0) + 1, self.laps)

    # -- per-frame update ----------------------------------------------------------
    def update(self, dt, car_prev_center, car_center):
        if self.go_flash > 0:
            self.go_flash = max(self.go_flash - dt, 0)

        if self.state == COUNTDOWN:
            self.countdown -= dt
            if self.countdown <= 0:
                self.state = RACING
                self.go_flash = GO_FLASH_SECONDS

        elif self.state == RACING:
            self.time += dt
            self.crossings += self.track.finish_crossing(car_prev_center, car_center)
            # (checkpoints will plug in here: only count a lap once every
            # checkpoint has been passed in order)
            if self.crossings >= self.laps:
                self._finish()

    def _finish(self):
        self.state = FINISHED
        self.final_time = self.time
        if self.best_time is None or self.final_time < self.best_time:
            self.best_time = self.final_time
            self.new_best = True
            self._save_best()

    # -- best time persistence -----------------------------------------------------
    def _load_best(self):
        if not self.best_time_file:   # None -> don't persist (e.g. AI training)
            return None
        try:
            with open(self.best_time_file) as f:
                return float(f.read().strip())
        except (OSError, ValueError):
            return None

    def _save_best(self):
        if not self.best_time_file:
            return
        try:
            with open(self.best_time_file, "w") as f:
                f.write(f"{self.best_time:.3f}\n")
        except OSError:
            pass


def format_time(seconds):
    if seconds is None:
        return "--:--.---"
    minutes, secs = divmod(seconds, 60)
    return f"{int(minutes)}:{secs:06.3f}"

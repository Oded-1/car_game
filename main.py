import pygame
import math
from methods import scale_image, blit_rotate_center, blit_text_center, draw_skid_mark
from track import Track, TRACK1_WALLS, TRACK1_BLOCKS

# initalize pygame 
pygame.init()



# Loading images
MAP_SCALE = 0.9
map1 = scale_image(pygame.image.load("public/track1.png"), MAP_SCALE)
map1_border = scale_image(pygame.image.load("public/track1_border.png"), MAP_SCALE)

# main screen -> screen size (640,640)
screen = pygame.display.set_mode((map1.get_width(), map1.get_height()))
pygame.display.set_caption("Car Game")

# Loading images
red_car = scale_image(pygame.image.load("public/car_red.png").convert_alpha(), 0.15)

# Track logic: grass detection (transparent pixels of the track image) and the
# tire barriers that block shortcuts.
track = Track(map1, TRACK1_WALLS, scale=MAP_SCALE, blocks=TRACK1_BLOCKS)
tire_walls = track.build_wall_surface()

# Var for game loop
running = True
clock = pygame.time.Clock()
delta_time = 0.1


# For text
font = pygame.font.Font(None, size = 30)


class AbstractCar:
    def __init__(self, max_vel, rotation_vel):
        self.img = self.IMG
        self.max_vel = max_vel
        self.rotation_vel = rotation_vel
        self.angle = 0
        self.x, self.y = self.START_POS
        self.acceleration = 300
        self.brake_power = 500
        self.friction = 60
        # forward_speed is the car's own notion of "how hard the engine/brakes
        # are pushing it along the direction it's facing". velocity is the
        # actual world-space velocity, which only catches up to forward_speed
        # at a finite rate (grip) -> when they diverge during a turn, the car
        # visibly slides instead of snapping onto the new heading.
        self.forward_speed = 0.0
        self.velocity = pygame.Vector2(0, 0)
        self.max_grip = 24.0
        self.min_grip = 11.0
        # handbrake: player-controlled drift, rather than the passive grip-loss above.
        self.handbrake_active = False
        self.handbrake_grip = 3.0
        self.handbrake_drag = 150
        self.handbrake_turn_boost = 1.25
        # grass: much lower top speed, weaker acceleration, extra drag and far
        # less grip. All of these blend in by how many wheels are on the grass.
        self.track = None
        self.grass = 0.0              # 0 = all wheels on asphalt, 1 = all on grass
        self.grass_speed_mult = 0.4
        self.grass_accel_mult = 0.5
        self.grass_drag = 420         # px/s^2 pulling speed down to the grass cap
        self.grass_rolling = 90       # extra rolling resistance on grass
        self.grass_grip_mult = 0.3
        # tire barriers: they soak up most of the impact (little bounce) and
        # scrub speed when you slide along them.
        self.wall_restitution = 0.25
        self.wall_scrape = 0.85
        self.last_impact = 0.0        # normal speed of the last wall hit (for effects / RL reward)

    def rotate(self, left=False, right=False, dt=1):
        speed_ratio = min(abs(self.forward_speed) / self.max_vel, 1)
        # steering stays crisp at low speed and falls off sharply (not linearly)
        # as the car approaches top speed, like a real car's steering authority.
        steer_factor = 1 - (speed_ratio ** 2.2) * 0.35
        if self.handbrake_active:
            steer_factor *= self.handbrake_turn_boost
        effective_rotation = self.rotation_vel * steer_factor
        if left:
            self.angle += effective_rotation*dt
        elif right:
            self.angle -= effective_rotation*dt

    def draw(self, scrn):
        blit_rotate_center(scrn, self.img, (self.x, self.y), self.angle)

    def move_forward(self, dt=1):
        speed_ratio = max(0, self.forward_speed) / self.max_vel
        # torque-curve-like accel: strong push low/mid range, sharp taper near max speed.
        accel_factor = max(0, 1 - speed_ratio ** 3)
        accel = self.acceleration * (1 - self.grass * (1 - self.grass_accel_mult))
        self.forward_speed = min(self.forward_speed + accel*accel_factor*dt, self.max_vel)
        self.move(dt=dt)

    def move_backward(self, dt=1):
        if self.forward_speed > 0:
            self.forward_speed = max(self.forward_speed - self.brake_power*dt, 0)
        else:
            reverse_max = self.max_vel / 2
            speed_ratio = max(0, -self.forward_speed) / reverse_max
            accel_factor = 1 - speed_ratio ** 3
            self.forward_speed = max(self.forward_speed - self.acceleration*0.6*accel_factor*dt, -reverse_max)
        self.move(dt=dt)

    # -- geometry helpers (screen space) ------------------------------------
    def center(self):
        return pygame.Vector2(self.x + self.img.get_width() / 2,
                              self.y + self.img.get_height() / 2)

    def forward_vector(self):
        # direction the car travels on screen when forward_speed > 0
        radians = math.radians(self.angle)
        return pygame.Vector2(math.sin(radians), math.cos(radians))

    def wheel_positions(self):
        c, fwd = self.center(), self.forward_vector()
        side = pygame.Vector2(-fwd.y, fwd.x)
        half_len = self.img.get_height() * 0.33
        half_w = self.img.get_width() * 0.38
        return [c + fwd * l + side * s for l in (half_len, -half_len) for s in (half_w, -half_w)]

    def collision_circles(self):
        # three circles down the car's length approximate its rotated body
        c, fwd = self.center(), self.forward_vector()
        r = self.img.get_width() * 0.5
        offset = self.img.get_height() / 2 - r
        return [(c + fwd * offset, r), (c, r), (c - fwd * offset, r)]

    # -- surfaces & walls ----------------------------------------------------
    def apply_surface(self, dt):
        if self.track is None:
            self.grass = 0.0
            return
        self.grass = self.track.grass_ratio(self.wheel_positions())
        if self.grass <= 0:
            return
        cap = self.max_vel * (1 - self.grass * (1 - self.grass_speed_mult))
        if self.forward_speed > cap:
            self.forward_speed = max(self.forward_speed - self.grass_drag*self.grass*dt, cap)
        elif self.forward_speed < -cap / 2:
            self.forward_speed = min(self.forward_speed + self.grass_drag*self.grass*dt, -cap / 2)
        rolling = self.grass_rolling * self.grass * dt
        if self.forward_speed > 0:
            self.forward_speed = max(self.forward_speed - rolling, 0)
        elif self.forward_speed < 0:
            self.forward_speed = min(self.forward_speed + rolling, 0)

    def resolve_walls(self):
        if self.track is None:
            return False
        hit = False
        for _ in range(3):  # a few passes settle corners where two walls meet
            moved = False
            for circle_center, radius in self.collision_circles():
                push, normal = self.track.push_out_circle(circle_center, radius)
                if push is None:
                    continue
                moved = hit = True
                self.x += push.x
                self.y += push.y
                if normal is None:
                    continue
                screen_vel = -self.velocity
                into_wall = screen_vel.dot(normal)
                if into_wall < 0:
                    self.last_impact = -into_wall
                    tangent = screen_vel - normal * into_wall
                    screen_vel = tangent * self.wall_scrape - normal * into_wall * self.wall_restitution
                    self.velocity = -screen_vel
                    # the engine's target speed has to drop too, or the grip
                    # model would just drive the car straight back into the wall
                    self.forward_speed = screen_vel.dot(self.forward_vector())
            if not moved:
                break
        return hit

    def move(self, dt=1):
        self.apply_surface(dt)

        if self.handbrake_active:
            # a locked rear wheel scrubs off speed; throttle can still fight this
            # if held at the same time, giving a classic power-slide.
            if self.forward_speed > 0:
                self.forward_speed = max(self.forward_speed - self.handbrake_drag*dt, 0)
            elif self.forward_speed < 0:
                self.forward_speed = min(self.forward_speed + self.handbrake_drag*dt, 0)

        radians = math.radians(self.angle)
        heading = pygame.Vector2(-math.sin(radians), -math.cos(radians))
        target_velocity = heading * self.forward_speed

        if self.handbrake_active:
            # grip collapses to a flat low value -> the slip angle (how far the
            # heading has pulled away from actual travel direction) can grow
            # large, and the player steers that angle directly: more steer-in
            # widens the slide, countersteer narrows it.
            grip = self.handbrake_grip
        else:
            # near-instant (glued) at low speed, sluggish (drifty) at high speed.
            speed_ratio = min(self.velocity.length() / self.max_vel, 1)
            grip = self.max_grip - (self.max_grip - self.min_grip) * speed_ratio
        # grass: the tires can't bite, so the car keeps sliding the way it was going
        grip *= 1 - self.grass * (1 - self.grass_grip_mult)
        self.velocity = self.velocity.lerp(target_velocity, min(grip * dt, 1))

        # sub-step the movement so a fast car (or a laggy frame) can't tunnel
        # through a tire wall in a single jump
        steps = max(1, math.ceil(self.velocity.length() * dt / 4))
        for _ in range(steps):
            self.x -= self.velocity.x * dt / steps
            self.y -= self.velocity.y * dt / steps
            self.resolve_walls()

    def slip_angle(self):
        if self.velocity.length() < 10:
            return 0.0
        radians = math.radians(self.angle)
        heading = pygame.Vector2(-math.sin(radians), -math.cos(radians))
        angle = abs(self.velocity.angle_to(heading))
        return min(angle, 360 - angle)

    def is_drifting(self, threshold_degrees=12):
        return self.slip_angle() > threshold_degrees

    def collide(self, mask, x=0, y=0):
        # pixel-perfect overlap test; wall blocking is handled by resolve_walls()
        car_mask = pygame.mask.from_surface(self.img)
        offset = (int(self.x - x), int(self.y - y))
        poi = mask.overlap(car_mask, offset)
        return poi

    def reset(self):
        self.x, self.y = self.START_POS
        self.angle = 0
        self.forward_speed = 0.0
        self.velocity = pygame.Vector2(0, 0)
        self.grass = 0.0
        self.last_impact = 0.0

class PlayerCar(AbstractCar):
    IMG = red_car
    START_POS = (50, 300)

    def reduce_speed(self, dt):
        # rolling resistance plus a speed-proportional drag term, so coasting
        # bleeds off speed faster at high speed than at a crawl (non-linear).
        drag = self.friction + abs(self.forward_speed) * 0.15
        drag *= 1 + self.grass * 1.5   # grass bleeds off coasting speed much faster
        if self.forward_speed > 0:
            self.forward_speed = max(self.forward_speed - drag*dt, 0)
        elif self.forward_speed < 0:
            self.forward_speed = min(self.forward_speed + drag*dt, 0)
        self.move(dt=dt)



def draw(scrn, imgs, player_car, skid_marks):
    for img, pos in imgs:
        scrn.blit(img, pos)

    for mark in skid_marks:
        fade = max(mark["life"] / mark["max_life"], 0)
        draw_skid_mark(scrn, mark["pos"], mark["angle"], int(mark["alpha"] * fade))

    player_car.draw(scrn)
    # tire walls are drawn last so the car slides *under* their edge on contact
    # rather than appearing to clip through them
    scrn.blit(tire_walls, (0, 0))

    if player_car.handbrake_active and player_car.is_drifting():
        blit_text_center(scrn, font, "DRIFTING")

    pygame.display.update()

def update_skid_marks(skid_marks, player_car, dt):
    for mark in skid_marks:
        mark["life"] -= dt
    skid_marks[:] = [m for m in skid_marks if m["life"] > 0]

    slip = player_car.slip_angle()
    if slip > 5 and player_car.velocity.length() > 30:
        radians = math.radians(player_car.angle)
        heading = pygame.Vector2(-math.sin(radians), -math.cos(radians))
        side = pygame.Vector2(heading.y, -heading.x) * (player_car.img.get_width() * 0.28)
        rear_center = (pygame.Vector2(player_car.x, player_car.y)
                       + pygame.Vector2(player_car.img.get_width(), player_car.img.get_height()) / 2
                       - heading * (player_car.img.get_height() * 0.4))

        intensity = min(slip / 40, 1)
        # a locked handbrake slide leaves dark rubber; plain cornering at speed
        # only leaves a faint scuff.
        alpha = int((90 + 120 * intensity) if player_car.handbrake_active else 40 * intensity)
        # sliding on grass churns up less visible rubber
        alpha = int(alpha * (1 - 0.6 * player_car.grass))

        for wheel_offset in (side, -side):
            skid_marks.append({
                "pos": rear_center + wheel_offset,
                "angle": player_car.angle,
                "life": 1.2,
                "max_life": 1.2,
                "alpha": alpha,
            })

    if len(skid_marks) > 400:
        del skid_marks[:-400]

def move_player(player_car, d_t):
    keysPressed = pygame.key.get_pressed()
    moved = False

    player_car.handbrake_active = keysPressed[pygame.K_SPACE]

    if keysPressed[pygame.K_LEFT] or keysPressed[pygame.K_a]:
        player_car.rotate(left=True, dt=d_t)
    if keysPressed[pygame.K_RIGHT] or keysPressed[pygame.K_d]:
        player_car.rotate(right=True, dt=d_t)
    if keysPressed[pygame.K_UP] or keysPressed[pygame.K_w]:
        moved = True
        player_car.move_forward(dt=d_t)
    if keysPressed[pygame.K_DOWN] or keysPressed[pygame.K_s]:
        moved = True
        player_car.move_backward(dt=d_t)

    if not moved:
        player_car.reduce_speed(dt =d_t)

# Varibles 
FPS = 60
images = [(map1, (0,0)), (map1_border, (0,0))]
player_car = PlayerCar(225, 210)  # pixels/sec   ,    degrees/sec
player_car.track = track
skid_marks = []

while running:
     # delta time normalizes lags/speeds of computer 
    delta_time = clock.tick(FPS)/1000
    delta_time = max(0.001, min(0.1, delta_time))   

    # check for events
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    move_player(player_car, delta_time)
    update_skid_marks(skid_marks, player_car, delta_time)


    # Check for key inputs
   


    # Update car position    
    

    # Collision with grass and tire walls happens inside player_car.move()
    # (see apply_surface / resolve_walls), so it is sub-stepped with the physics.

    
    # Clear previous frame
    screen.fill((22,222,32))
    
    draw(screen, images, player_car, skid_marks)

    # Draw walls/hitboxes ~~~~~
    
    # Draw car onto surface - screen
    

    # Render and draw text on screen
    
    # Display all new changes to screen

    
    

pygame.quit()
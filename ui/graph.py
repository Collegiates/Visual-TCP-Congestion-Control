import pygame


class RollingGraph:
    def __init__(self, rect: pygame.Rect, color: tuple[int, int, int], title: str) -> None:
        self.rect = rect
        self.color = color
        self.title = title

    def draw(self, surface: pygame.Surface, values: list[float], font: pygame.font.Font) -> None:
        pygame.draw.rect(surface, (30, 30, 30), self.rect, border_radius=6)
        pygame.draw.rect(surface, (85, 85, 85), self.rect, 1, border_radius=6)
        label = font.render(self.title, True, (215, 215, 215))
        surface.blit(label, (self.rect.x + 8, self.rect.y + 4))

        if len(values) < 2:
            return

        mx = max(max(values), 1e-6)
        points = []
        inner = self.rect.inflate(-10, -22)
        for i, v in enumerate(values):
            x = inner.x + int(i / max(1, len(values) - 1) * inner.width)
            y = inner.bottom - int((v / mx) * inner.height)
            points.append((x, y))
        if len(points) >= 2:
            pygame.draw.lines(surface, self.color, False, points, 2)

# small box helpers, boxes are (x1, y1, x2, y2) in pixels


def area(box):
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def intersection(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    return (x2 - x1) * (y2 - y1)


def covered(inner, outer):
    # how much of `inner` is inside `outer` (0..1)
    a = area(inner)
    return intersection(inner, outer) / a if a else 0.0


def overlap(a, b):
    # intersection over the smaller box: a vest box can be bigger than the torso
    # region when the person box is cut, so plain IoU would miss it
    smaller = min(area(a), area(b))
    return intersection(a, b) / smaller if smaller else 0.0


def head_region(person):
    # top part of the person box, a bit wider because helmets stick out
    x1, y1, x2, y2 = person
    w, h = x2 - x1, y2 - y1
    return (x1 - 0.15 * w, y1 - 0.10 * h, x2 + 0.15 * w, y1 + 0.35 * h)


def torso_region(person):
    x1, y1, x2, y2 = person
    w, h = x2 - x1, y2 - y1
    return (x1 - 0.10 * w, y1 + 0.10 * h, x2 + 0.10 * w, y1 + 0.75 * h)


def foot_point(box):
    return ((box[0] + box[2]) / 2, box[3])


def point_in_polygon(point, polygon):
    # ray casting
    x, y = point
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            x_cross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_cross:
                inside = not inside
    return inside


def to_pixels(polygon, width, height):
    return [(x * width, y * height) for x, y in polygon]

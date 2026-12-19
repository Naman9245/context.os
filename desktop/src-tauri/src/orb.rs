//! Where the orb's window goes (F2.3): bottom right of the screen's work area by
//! default, so never over the taskbar; or where the student dragged it. It grows
//! from that corner as its words come in, and always stays on screen.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

impl Rect {
    /// The bottom-right corner, which the orb grows from.
    pub fn corner(&self) -> (i32, i32) {
        (self.x + self.w, self.y + self.h)
    }
}

/// Space between the orb and the edges of the work area, in CSS pixels.
pub const MARGIN: f64 = 12.0;

/// The orb's window (screen pixels) for its size in screen pixels, on the work
/// area of its monitor; `corner` is where the student left its bottom-right corner.
pub fn place(work: Rect, scale: f64, size: (i32, i32), corner: Option<(i32, i32)>) -> Rect {
    let margin = (MARGIN * scale).round() as i32;
    let w = size.0.clamp(1, work.w.max(1));
    let h = size.1.clamp(1, work.h.max(1));
    let (right, bottom) = corner.unwrap_or((work.x + work.w - margin, work.y + work.h - margin));
    Rect { x: (right - w).clamp(work.x, work.x + work.w - w), y: (bottom - h).clamp(work.y, work.y + work.h - h), w, h }
}

#[cfg(test)]
mod tests {
    use super::*;

    // A 1920 x 1080 screen with a 48 px taskbar at the bottom, at 125%.
    const WORK: Rect = Rect { x: 0, y: 0, w: 1920, h: 1032 };

    #[test]
    fn starts_bottom_right_above_the_taskbar() {
        let r = place(WORK, 1.25, (450, 150), None);
        assert_eq!(r, Rect { x: 1920 - 15 - 450, y: 1032 - 15 - 150, w: 450, h: 150 });
    }

    #[test]
    fn grows_up_from_where_it_was_left() {
        let small = place(WORK, 1.0, (360, 100), Some((800, 600)));
        let big = place(WORK, 1.0, (360, 300), Some((800, 600)));
        assert_eq!(small.corner(), (800, 600));
        assert_eq!(big.corner(), (800, 600));
        assert_eq!(big.y, 300);
    }

    #[test]
    fn stays_on_screen() {
        // Left in a corner of a monitor that's gone, or dragged half off the screen.
        let r = place(WORK, 1.0, (360, 200), Some((-500, 5000)));
        assert_eq!((r.x, r.y), (0, 1032 - 200));
        let r = place(WORK, 1.0, (360, 200), Some((100, 50)));
        assert_eq!((r.x, r.y), (0, 0));
        // Taller than the screen: as tall as the work area, at its top.
        let r = place(WORK, 1.0, (360, 4000), None);
        assert_eq!((r.y, r.h), (0, 1032));
    }

    fn contains(area: Rect, (x, y): (i32, i32)) -> bool {
        x >= area.x && x <= area.x + area.w && y >= area.y && y <= area.y + area.h
    }

    #[test]
    fn works_on_a_second_monitor() {
        let right = Rect { x: 1920, y: -200, w: 2560, h: 1400 };
        let r = place(right, 1.5, (540, 225), None);
        assert_eq!(r.corner(), (1920 + 2560 - 18, -200 + 1400 - 18));
        assert!(contains(right, r.corner()));
        assert!(!contains(WORK, r.corner()));
    }
}

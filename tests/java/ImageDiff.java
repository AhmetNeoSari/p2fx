import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.File;
import javax.imageio.ImageIO;

// Compares a rendered screen with Penpot's board thumbnail (Stage 6 visual check).
// Usage: ImageDiff <reference.png> <actual.png> <diff.png> <tolerance 0-255>
// The actual image is scaled to the reference size when they differ. A pixel differs when
// one colour channel is off by more than the tolerance; the diff image shows those pixels in
// red over a faded reference. Prints: "pixels <n> differing <m>".
public final class ImageDiff {
    private ImageDiff() {
    }

    public static void main(String[] args) throws Exception {
        BufferedImage reference = ImageIO.read(new File(args[0]));
        BufferedImage actual = ImageIO.read(new File(args[1]));
        int tolerance = Integer.parseInt(args[3]);
        int w = reference.getWidth();
        int h = reference.getHeight();
        if (actual.getWidth() != w || actual.getHeight() != h) {
            BufferedImage scaled = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
            java.awt.Graphics2D g = scaled.createGraphics();
            g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
            g.drawImage(actual, 0, 0, w, h, null);
            g.dispose();
            actual = scaled;
        }
        BufferedImage diff = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
        long differing = 0;
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int a = flatten(reference.getRGB(x, y));
                int b = flatten(actual.getRGB(x, y));
                int delta = Math.max(Math.abs(((a >> 16) & 255) - ((b >> 16) & 255)),
                        Math.max(Math.abs(((a >> 8) & 255) - ((b >> 8) & 255)), Math.abs((a & 255) - (b & 255))));
                if (delta > tolerance) {
                    differing++;
                    diff.setRGB(x, y, 0xff0000);
                } else {
                    int grey = (((a >> 16) & 255) + ((a >> 8) & 255) + (a & 255)) / 3;
                    int faded = 200 + grey * 55 / 255;
                    diff.setRGB(x, y, (faded << 16) | (faded << 8) | faded);
                }
            }
        }
        ImageIO.write(diff, "png", new File(args[2]));
        System.out.println("pixels " + ((long) w * h) + " differing " + differing);
    }

    // composites a pixel over white (thumbnails may be transparent outside the board)
    private static int flatten(int argb) {
        int alpha = (argb >>> 24) & 255;
        int r = ((argb >> 16) & 255) * alpha / 255 + 255 - alpha;
        int g = ((argb >> 8) & 255) * alpha / 255 + 255 - alpha;
        int b = (argb & 255) * alpha / 255 + 255 - alpha;
        return (r << 16) | (g << 8) | b;
    }
}

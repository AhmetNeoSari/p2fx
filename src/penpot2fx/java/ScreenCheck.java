// Part of penpot2fx (not generated code): `p2fx verify` compiles and runs this program against a
// generated project. It opens every screen with the mock backend, writes a PNG of it and,
// when a reference picture is given, a difference picture.
//
// Usage: ScreenCheck <base package> <output folder> <tolerance 0-255> <settle ms>
//                    CONSTANT=Name=reference.png ...   (reference "-": none)
// Prints one line a screen:
//   SCREEN <Name> <width> <height> <pixels> <differing>   (pixels and differing "-" without reference)
//   FAILED <Name> <message>
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.File;
import java.lang.reflect.Method;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executor;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import javafx.application.Platform;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.image.PixelReader;
import javafx.scene.image.WritableImage;
import javafx.stage.Stage;
import javax.imageio.ImageIO;

public final class ScreenCheck {
    private ScreenCheck() {
    }

    public static void main(String[] args) throws Exception {
        String base = args[0];
        File out = new File(args[1]);
        int tolerance = Integer.parseInt(args[2]);
        long settle = Long.parseLong(args[3]);
        CountDownLatch started = new CountDownLatch(1);
        Platform.startup(started::countDown);
        started.await();
        Platform.setImplicitExit(false);

        Class<?> screenType = Class.forName(base + ".frontend.Screen");
        Class<?> navigatorType = Class.forName(base + ".frontend.FxNavigator");
        Class<?> factoryType = Class.forName(base + ".frontend.ViewFactory");
        Class<?> backendType = Class.forName(base + ".contract.Backend");
        Object backend = Class.forName(base + ".contract.Backends").getMethod("fromSystemProperty").invoke(null);
        Object navigator = call(() -> {
            Object nav = navigatorType.getConstructor(Stage.class, Consumer.class)
                    .newInstance(new Stage(), (Consumer<String>) url -> { });
            Object factory = factoryType.getConstructor(backendType, Class.forName(base + ".frontend.Navigator"),
                    Executor.class).newInstance(backend, nav, (Executor) Platform::runLater);
            navigatorType.getMethod("attach", factoryType).invoke(nav, factory);
            return nav;
        });
        Method view = navigatorType.getMethod("view", screenType);
        for (int i = 4; i < args.length; i++) {
            String[] item = args[i].split("=", 3);
            String name = item[1];
            try {
                Object screen = screenType.getMethod("valueOf", String.class).invoke(null, item[0]);
                double width = (Double) screenType.getMethod("width").invoke(screen);
                double height = (Double) screenType.getMethod("height").invoke(screen);
                Object loaded = call(() -> view.invoke(navigator, screen));
                Parent root = (Parent) loaded.getClass().getMethod("root").invoke(loaded);
                Object viewModel = loaded.getClass().getMethod("viewModel").invoke(loaded);
                call(() -> {
                    new Scene(root, width, height);
                    viewModel.getClass().getMethod("activate").invoke(viewModel);
                    return null;
                });
                Thread.sleep(settle);  // the mock answers loads after app.mock.delay
                BufferedImage actual = call(() -> {
                    root.applyCss();
                    root.layout();
                    return picture(root.snapshot(null, null));
                });
                call(() -> viewModel.getClass().getMethod("deactivate").invoke(viewModel));
                ImageIO.write(actual, "png", new File(out, name + ".png"));
                if (item[2].equals("-")) {
                    System.out.println("SCREEN " + name + " " + actual.getWidth() + " " + actual.getHeight() + " - -");
                } else {
                    BufferedImage reference = ImageIO.read(new File(item[2]));
                    if (reference == null) {
                        throw new IllegalArgumentException("not a picture: " + item[2]);
                    }
                    long differing = diff(reference, actual, tolerance, new File(out, name + "-diff.png"));
                    System.out.println("SCREEN " + name + " " + actual.getWidth() + " " + actual.getHeight() + " "
                            + ((long) reference.getWidth() * reference.getHeight()) + " " + differing);
                }
            } catch (Exception e) {
                Throwable cause = e;
                while (cause.getCause() != null) {
                    cause = cause.getCause();
                }
                System.out.println("FAILED " + name + " " + cause.getClass().getSimpleName() + ": "
                        + String.valueOf(cause.getMessage()).replace('\n', ' '));
            }
        }
        Platform.exit();
        System.exit(0);
    }

    // Compares at the reference size (the actual picture is scaled when they differ). A pixel
    // differs when one colour channel is off by more than the tolerance; the difference picture
    // shows those pixels in red over a faded reference.
    private static long diff(BufferedImage reference, BufferedImage actual, int tolerance, File target)
            throws Exception {
        int w = reference.getWidth();
        int h = reference.getHeight();
        if (actual.getWidth() != w || actual.getHeight() != h) {
            BufferedImage scaled = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
            Graphics2D g = scaled.createGraphics();
            g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
            g.drawImage(actual, 0, 0, w, h, null);
            g.dispose();
            actual = scaled;
        }
        BufferedImage picture = new BufferedImage(w, h, BufferedImage.TYPE_INT_RGB);
        long differing = 0;
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int a = flatten(reference.getRGB(x, y));
                int b = flatten(actual.getRGB(x, y));
                int delta = Math.max(Math.abs(((a >> 16) & 255) - ((b >> 16) & 255)),
                        Math.max(Math.abs(((a >> 8) & 255) - ((b >> 8) & 255)), Math.abs((a & 255) - (b & 255))));
                if (delta > tolerance) {
                    differing++;
                    picture.setRGB(x, y, 0xff0000);
                } else {
                    int grey = (((a >> 16) & 255) + ((a >> 8) & 255) + (a & 255)) / 3;
                    int faded = 200 + grey * 55 / 255;
                    picture.setRGB(x, y, (faded << 16) | (faded << 8) | faded);
                }
            }
        }
        ImageIO.write(picture, "png", target);
        return differing;
    }

    // composites a pixel over white (exports may be transparent outside the board)
    private static int flatten(int argb) {
        int alpha = (argb >>> 24) & 255;
        int r = ((argb >> 16) & 255) * alpha / 255 + 255 - alpha;
        int g = ((argb >> 8) & 255) * alpha / 255 + 255 - alpha;
        int b = (argb & 255) * alpha / 255 + 255 - alpha;
        return (r << 16) | (g << 8) | b;
    }

    // javafx-swing is not a dependency of the generated project: copy the pixels by hand
    private static BufferedImage picture(WritableImage image) {
        int w = (int) image.getWidth();
        int h = (int) image.getHeight();
        BufferedImage out = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        PixelReader reader = image.getPixelReader();
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                out.setRGB(x, y, reader.getArgb(x, y));
            }
        }
        return out;
    }

    private static <T> T call(Callable<T> task) throws Exception {
        CompletableFuture<T> result = new CompletableFuture<>();
        Platform.runLater(() -> {
            try {
                result.complete(task.call());
            } catch (Throwable e) {
                result.completeExceptionally(e);
            }
        });
        return result.get(60, TimeUnit.SECONDS);
    }
}

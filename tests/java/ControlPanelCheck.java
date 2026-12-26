// Test program (not generated): ADR-005 live state and commands on the generated ControlPanel.
import com.example.myapp.contract.Backends;
import com.example.myapp.frontend.FxNavigator;
import com.example.myapp.frontend.LoadedView;
import com.example.myapp.frontend.Screen;
import com.example.myapp.frontend.ViewFactory;
import java.nio.file.Paths;
import java.util.concurrent.atomic.AtomicInteger;
import javafx.application.Platform;
import javafx.css.PseudoClass;
import javafx.scene.Node;
import javafx.scene.control.Button;
import javafx.scene.control.Label;
import javafx.scene.control.TextField;
import javafx.scene.control.ToggleButton;
import javafx.stage.Stage;

public final class ControlPanelCheck {
    private static boolean has(Node node, String pseudoClass) {
        return node.getPseudoClassStates().contains(PseudoClass.getPseudoClass(pseudoClass));
    }

    public static void main(String[] args) throws Exception {
        String scenario = args[0];
        Fx.start();
        FxNavigator navigator = Fx.call(() -> {
            FxNavigator nav = new FxNavigator(new Stage(), url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.CONTROL_PANEL);
            return nav;
        });
        LoadedView panel = Fx.call(() -> navigator.view(Screen.CONTROL_PANEL));
        Button pump = (Button) panel.root().lookup("#pump");
        ToggleButton valve = (ToggleButton) panel.root().lookup("#valve");
        Label pressure = (Label) panel.root().lookup("#pressure");
        TextField setpoint = (TextField) panel.root().lookup("#setpoint");
        Button apply = (Button) panel.root().lookup("#apply");
        Label error = (Label) panel.root().lookup("#errorMessage");
        switch (scenario) {
            case "live": {
                // status: the initial state arrives through the feed and becomes a pseudo-class
                Fx.await("pump :on", 3000, () -> has(pump, "on"));
                Fx.run(pump::fire);
                Fx.check(Fx.call(() -> has(pump, "pending")), "pump :pending while the command runs");
                Fx.await("pump :off", 3000, () -> has(pump, "off") && !has(pump, "on") && !has(pump, "pending"));
                // switch: shows the confirmed value only, never the user's click
                Fx.check(!Fx.call(valve::isSelected), "valve starts off");
                Fx.run(valve::fire);
                Fx.check(!Fx.call(valve::isSelected), "valve waits for the backend");
                Fx.check(Fx.call(() -> has(valve, "pending")), "valve :pending");
                Fx.await("valve on", 3000, () -> valve.isSelected() && !has(valve, "pending"));
                // stream: at most maxRate (30) refreshes a second although the mock pushes 60
                AtomicInteger changes = new AtomicInteger();
                Fx.run(() -> pressure.textProperty().addListener((o, a, b) -> changes.incrementAndGet()));
                Thread.sleep(2000);
                int count = changes.get();
                System.out.println("PRESSURE UPDATES IN 2 S: " + count + ", TEXT: " + Fx.call(pressure::getText));
                Fx.check(count >= 20 && count <= 62, "update rate out of range: " + count);
                Fx.check(Fx.call(pressure::getText).endsWith(" bar"), "format flag applied");
                // command with a request field
                Fx.run(() -> setpoint.setText("12.5"));
                Fx.run(apply::fire);
                Fx.check(Fx.call(apply::isDisabled), "apply disabled while running");
                Fx.await("apply done", 3000, () -> !apply.isDisabled());
                Fx.check(Fx.call(error::getText).trim().isEmpty(), "no error");
                // leaving the screen stops the feed
                Fx.run(panel.viewModel()::deactivate);
                Thread.sleep(200);
                String frozen = Fx.call(pressure::getText);
                Thread.sleep(500);
                Fx.check(frozen.equals(Fx.call(pressure::getText)), "feed must stop after leaving");
                break;
            }
            case "fail":
                Fx.run(valve::fire);
                Fx.await("error text", 3000, () -> !error.getText().trim().isEmpty() && !has(valve, "pending"));
                Fx.check(!Fx.call(valve::isSelected), "valve stays off when the command fails");
                System.out.println("ERROR TEXT: " + Fx.call(error::getText));
                break;
            case "snapshot":
                Fx.await("pump :on", 3000, () -> has(pump, "on"));
                Fx.snapshot(panel.root(), Paths.get(args[1]).resolve("control_panel.png"));
                break;
            default:
                throw new IllegalArgumentException(scenario);
        }
        System.out.println("OK " + scenario);
        Platform.exit();
        System.exit(0);
    }
}

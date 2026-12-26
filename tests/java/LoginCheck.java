// Test program (not generated): SPEC Ek B expected behaviour 1-4 on the generated Login app.
import com.example.login.contract.Backends;
import com.example.login.frontend.FxNavigator;
import com.example.login.frontend.LoadedView;
import com.example.login.frontend.Screen;
import com.example.login.frontend.ViewFactory;
import java.nio.file.Path;
import java.nio.file.Paths;
import javafx.application.Platform;
import javafx.scene.control.Button;
import javafx.scene.control.Label;
import javafx.scene.control.TextField;
import javafx.stage.Stage;

public final class LoginCheck {
    public static void main(String[] args) throws Exception {
        String scenario = args[0];
        Path out = Paths.get(args[1]);
        Fx.start();
        FxNavigator navigator = Fx.call(() -> {
            FxNavigator nav = new FxNavigator(new Stage(), url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.LOGIN);
            return nav;
        });
        LoadedView login = Fx.call(() -> navigator.view(Screen.LOGIN));
        TextField username = (TextField) login.root().lookup("#username");
        Button button = (Button) login.root().lookup("#login");
        Label error = (Label) login.root().lookup("#errorMessage");
        switch (scenario) {
            case "snapshot":
                for (Screen screen : Screen.values()) {
                    Fx.run(() -> navigator.goTo(screen));
                    Fx.snapshot(navigator.view(screen).root(), out.resolve(screen.name().toLowerCase() + ".png"));
                }
                break;
            case "empty":
                // Ek B 1: canLogin() written by hand: nothing happens with an empty user name
                Fx.run(button::fire);
                Thread.sleep(800);
                Fx.check(!Fx.call(button::isDisabled), "button must stay enabled");
                Fx.check(Fx.call(navigator::current) == Screen.LOGIN, "must stay on Login");
                break;
            case "ok":
                // Ek B 2: the button is disabled for a moment, then Dashboard opens
                Fx.run(() -> username.setText("ahmet"));
                Fx.run(button::fire);
                Fx.check(Fx.call(button::isDisabled), "button must be disabled while running");
                Fx.await("Dashboard", 5000, () -> navigator.current() == Screen.DASHBOARD);
                Fx.check(!Fx.call(button::isDisabled), "button enabled again");
                break;
            case "fail":
            case "real":
                // Ek B 3 / 4: the error text appears and the button is enabled again
                Fx.run(() -> username.setText("ahmet"));
                Fx.run(button::fire);
                Fx.await("error text", 5000, () -> !error.getText().trim().isEmpty() && !button.isDisabled());
                Fx.check(Fx.call(navigator::current) == Screen.LOGIN, "must stay on Login");
                System.out.println("ERROR TEXT: " + Fx.call(error::getText));
                break;
            default:
                throw new IllegalArgumentException(scenario);
        }
        System.out.println("OK " + scenario);
        Platform.exit();
        System.exit(0);
    }
}

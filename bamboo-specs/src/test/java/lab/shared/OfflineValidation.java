package lab.shared;

import com.atlassian.bamboo.specs.api.builders.plan.Plan;
import com.atlassian.bamboo.specs.api.exceptions.PropertiesValidationException;
import com.atlassian.bamboo.specs.api.util.EntityPropertiesBuilders;

/**
 * The offline validation every plan's SpecTest owns (lab/README.md, "Adding a plan"): Bamboo's own checks on
 * the plan, run with no server.
 */
public final class OfflineValidation {

    private OfflineValidation() {
    }

    /**
     * Fails the test with Bamboo's own reason when it rejects the plan. Only PropertiesValidationException is
     * Bamboo's verdict on the plan; any other exception is a bug in the spec code and stays a test error.
     */
    public static void assertOfflineValid(Plan plan) {
        try {
            EntityPropertiesBuilders.build(plan);
        } catch (PropertiesValidationException rejected) {
            throw new AssertionError("Bamboo's offline validation rejects the plan: " + rejected.getMessage(), rejected);
        }
    }
}

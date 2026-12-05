package lab.agentimage;

import static lab.shared.OfflineValidation.assertOfflineValid;

import org.junit.Test;

public class BuildAgentImageSpecTest {

    @Test
    public void planIsOfflineValid() {
        assertOfflineValid(new BuildAgentImageSpec().plan());
    }
}

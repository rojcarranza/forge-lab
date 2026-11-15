package lab.setlist;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import com.atlassian.bamboo.specs.api.builders.permission.PermissionType;
import com.atlassian.bamboo.specs.api.model.plan.PlanProperties;
import com.atlassian.bamboo.specs.api.util.EntityPropertiesBuilders;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import org.junit.Test;

public class SetlistSpecTest {

    private static Map<String, PlanProperties> byKey() {
        Map<String, PlanProperties> plans = new LinkedHashMap<>();
        for (PlanProperties plan : new SetlistSpec().plans().stream()
                .map(EntityPropertiesBuilders::build).collect(Collectors.toList())) {
            plans.put(plan.getProject().getKey().getKey() + "-" + plan.getKey().getKey(), plan);
        }
        return plans;
    }

    @Test
    public void validatesOffline() {
        EntityPropertiesBuilders.build(new SetlistSpec().repository());
        assertEquals(
                List.of("SETLIST-IT", "SETLIST-PACKAGE", "SETLIST-CI", "SETLIST-LOAD",
                        "SETLIST-DEPLOY", "SETLIST-SMOKE"),
                List.copyOf(byKey().keySet()));
    }

    @Test
    public void ciFansOutToIntegrationTestsAndPackage() {
        Set<String> children = byKey().get("SETLIST-CI").getDependenciesProperties().getChildPlans().stream()
                .map(c -> c.getProjectKey().getKey() + "-" + c.getKey().getKey())
                .collect(Collectors.toSet());
        assertEquals(Set.of("SETLIST-IT", "SETLIST-PACKAGE"), children);
        // Children must be published before their parent.
        List<String> order = List.copyOf(byKey().keySet());
        assertTrue(order.indexOf("SETLIST-IT") < order.indexOf("SETLIST-CI"));
        assertTrue(order.indexOf("SETLIST-PACKAGE") < order.indexOf("SETLIST-CI"));
    }

    @Test
    public void deployTakesTheFiveVariablesBamAsksFor() {
        List<String> names = byKey().get("SETLIST-DEPLOY").getVariables().stream()
                .map(v -> v.getName()).collect(Collectors.toList());
        assertEquals(List.of("environment", "version", "region", "replicas", "db_password"), names);
    }

    @Test
    public void ciAndItsChildrenFollowFeatureBranches() {
        for (String key : List.of("SETLIST-CI", "SETLIST-IT", "SETLIST-PACKAGE")) {
            assertEquals(key, "^feat/.*", byKey().get(key).getPlanBranchManagementProperties()
                    .getCreatePlanBranch().getMatchingPattern());
        }
    }

    @Test
    public void everyPlanLetsSignedInUsersViewConfigureAndBuild() {
        var perms = new SetlistSpec().permissions().stream()
                .map(EntityPropertiesBuilders::build).collect(Collectors.toList());
        assertEquals(byKey().size(), perms.size());
        for (var p : perms) {
            assertEquals(Set.of(PermissionType.VIEW, PermissionType.VIEW_CONFIGURATION, PermissionType.BUILD),
                    p.getPermissions().getLoggedInUserPermissions().getPermissionTypes());
        }
        assertEquals(byKey().keySet(), perms.stream()
                .map(p -> "SETLIST-" + p.getPlanIdentifier().getKey().getKey())
                .collect(Collectors.toSet()));
    }
}

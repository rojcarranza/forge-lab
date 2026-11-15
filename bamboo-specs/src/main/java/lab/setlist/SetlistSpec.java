package lab.setlist;

import com.atlassian.bamboo.specs.api.BambooSpec;
import com.atlassian.bamboo.specs.api.builders.BambooKey;
import com.atlassian.bamboo.specs.api.builders.Variable;
import com.atlassian.bamboo.specs.api.builders.permission.PermissionType;
import com.atlassian.bamboo.specs.api.builders.permission.Permissions;
import com.atlassian.bamboo.specs.api.builders.permission.PlanPermissions;
import com.atlassian.bamboo.specs.api.builders.plan.Job;
import com.atlassian.bamboo.specs.api.builders.plan.Plan;
import com.atlassian.bamboo.specs.api.builders.plan.PlanIdentifier;
import com.atlassian.bamboo.specs.api.builders.plan.Stage;
import com.atlassian.bamboo.specs.api.builders.plan.artifact.Artifact;
import com.atlassian.bamboo.specs.api.builders.plan.branches.BranchCleanup;
import com.atlassian.bamboo.specs.api.builders.plan.branches.PlanBranchManagement;
import com.atlassian.bamboo.specs.api.builders.plan.configuration.ConcurrentBuilds;
import com.atlassian.bamboo.specs.api.builders.plan.dependencies.Dependencies;
import com.atlassian.bamboo.specs.api.builders.project.Project;
import com.atlassian.bamboo.specs.api.builders.repository.VcsRepositoryIdentifier;
import com.atlassian.bamboo.specs.api.builders.requirement.Requirement;
import com.atlassian.bamboo.specs.builders.repository.git.GitRepository;
import com.atlassian.bamboo.specs.builders.task.ScriptTask;
import com.atlassian.bamboo.specs.builders.task.TestParserTask;
import com.atlassian.bamboo.specs.builders.task.VcsCheckoutTask;
import com.atlassian.bamboo.specs.builders.trigger.RepositoryPollingTrigger;
import com.atlassian.bamboo.specs.util.BambooServer;
import java.time.Duration;
import java.util.List;
import lab.shared.SpecConstants;

/**
 * SETLIST: a small Go web service (songs, keys, setlists) with the pipelines a
 * real team has: CI that fans out to integration tests and packaging, a
 * parameterised deploy, a smoke test, and a load test. They give bam
 * (the Bamboo CLI) real builds to demonstrate against. See
 * lab/setlist/README.md.
 *
 * <p>The service and the script every job runs (ci/setlist_step.py) live in the
 * setlist-service repository, as AGENT-BUILD does with bamboo-agent; this
 * directory holds only the plans. Plans use one linked repository, published
 * first, so a branch plan's children build the same branch.
 */
@BambooSpec
public class SetlistSpec {

    static final String PROJECT_KEY = "SETLIST";
    static final String REPO = "setlist-service";
    static final String REPO_URL = "https://github.com/rojcarranza/setlist-service.git";
    static final String STEP = "ci/setlist_step.py";
    static final String RESULTS = "test-results/*.xml";
    static final Duration POLL_PERIOD = Duration.ofMinutes(2);

    GitRepository repository() {
        return new GitRepository().name(REPO).url(REPO_URL).branch("main");
    }

    private static Project project() {
        return new Project().key(new BambooKey(PROJECT_KEY)).name("setlist");
    }

    private static Plan plan(String key, String name, String description) {
        return new Plan(project(), name, new BambooKey(key))
                .description(description)
                .pluginConfigurations(new ConcurrentBuilds().useSystemWideDefault(false))
                .linkedRepositories(new VcsRepositoryIdentifier().name(REPO));
    }

    private static PlanBranchManagement featureBranches() {
        return new PlanBranchManagement()
                .createForVcsBranchMatching("^feat/.*")
                .delete(new BranchCleanup().whenRemovedFromRepositoryAfterDays(1))
                .triggerBuildsLikeParentPlan()
                .notificationDisabled();
    }

    /** docker, kubectl and the integration marker all live on the host agent. */
    private static Requirement host() {
        return new Requirement("agent.role").matchValue("host").matchType(Requirement.MatchType.EQUALS);
    }

    private static Job job(String name, String key, String step) {
        return new Job(name, new BambooKey(key)).requirements(host()).tasks(
                new VcsCheckoutTask().description("checkout").addCheckoutOfDefaultRepository(),
                new ScriptTask().description(name).inlineBody(STEP + " " + step));
    }

    /** The JUnit parser is a final task so it still reads results after a failure. */
    private static Job testJob(String name, String key, String step) {
        return job(name, key, step)
                .finalTasks(TestParserTask.createJUnitParserTask().resultDirectories(RESULTS));
    }

    private static PlanIdentifier child(String key) {
        return new PlanIdentifier(PROJECT_KEY, key);
    }

    Plan integration() {
        return plan("IT", "Integration tests",
                "End-to-end tests against the real HTTP server; the first attempt of every 4th build fails on a chat timeout")
                .planBranchManagement(featureBranches())
                .stages(new Stage("Test").jobs(testJob("Integration", "INT", "integration")));
    }

    Plan pack() {
        return plan("PACKAGE", "Package", "Versioned linux binary as a tarball artifact")
                .planBranchManagement(featureBranches())
                .stages(new Stage("Package").jobs(job("Package", "PKG", "package")
                        .artifacts(new Artifact("setlist").copyPattern("dist/*.tar.gz"))));
    }

    Plan ci() {
        return plan("CI", "CI", "Format, vet and unit tests on main and feat/* branches, then integration tests and packaging")
                .triggers(new RepositoryPollingTrigger().withPollingPeriod(POLL_PERIOD))
                .planBranchManagement(featureBranches())
                .stages(new Stage("Build").jobs(testJob("Unit", "UNIT", "unit")))
                .dependencies(new Dependencies().childPlans(child("IT"), child("PACKAGE")));
    }

    Plan load() {
        return plan("LOAD", "Load test", "Holds the service under load for about three minutes; fails on errors or a slow p95")
                .stages(new Stage("Load").jobs(job("Load", "LOAD", "load --seconds 180")));
    }

    Plan deploy() {
        return plan("DEPLOY", "Deploy", "Builds the image and rolls it out to namespace the setlist-ENVIRONMENT namespace")
                .variables(
                        new Variable("environment", "dev"),
                        new Variable("version", ""),
                        new Variable("region", "eu"),
                        new Variable("replicas", "2"),
                        // Bamboo masks it by name; never a real secret.
                        new Variable("db_password", "changeme"))
                .stages(new Stage("Deploy").jobs(job("Deploy", "DEP",
                        "deploy --environment \"$bamboo_environment\" --version \"$bamboo_version\""
                                + " --region \"$bamboo_region\" --replicas \"$bamboo_replicas\""
                                + " --db-password \"$bamboo_db_password\"")));
    }

    Plan smoke() {
        return plan("SMOKE", "Smoke test", "Checks /health and /api/setlists on a deployed environment")
                .variables(new Variable("environment", "dev"), new Variable("version", ""))
                .stages(new Stage("Smoke").jobs(testJob("Smoke", "SMK",
                        "smoke --environment \"$bamboo_environment\" --version \"$bamboo_version\"")));
    }

    /** Publish order: Bamboo refuses a dependency on a plan that does not exist yet. */
    List<Plan> plans() {
        return List.of(integration(), pack(), ci(), load(), deploy(), smoke());
    }

    /**
     * Any signed-in user may view and run every plan: the demo user is not an
     * admin. Fine for a throwaway lab; do not copy this to a shared Bamboo.
     */
    List<PlanPermissions> permissions() {
        return plans().stream()
                .map(p -> new PlanPermissions(new PlanIdentifier(PROJECT_KEY, p.getKey().toString()))
                        .permissions(new Permissions()
                                .loggedInUserPermissions(PermissionType.VIEW, PermissionType.VIEW_CONFIGURATION, PermissionType.BUILD)))
                .collect(java.util.stream.Collectors.toList());
    }

    public static void main(String[] args) {
        BambooServer server = new BambooServer(SpecConstants.BAMBOO_URL);
        SetlistSpec spec = new SetlistSpec();
        server.publish(spec.repository());
        for (Plan plan : spec.plans()) {
            server.publish(plan);
        }
        for (PlanPermissions permissions : spec.permissions()) {
            server.publish(permissions);
        }
    }
}

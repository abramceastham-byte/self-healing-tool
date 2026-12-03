# Notes for the agent

- First write a JUnit test that reproduces the error and fails, then make the smallest fix that makes it pass.
- Put tests under `src/test/java/`, in the same package as the class under test, named `*Test.java`.
- Use the JUnit version already in the build file (JUnit 5 `org.junit.jupiter` unless the project uses JUnit 4).
- Do not change public method signatures or API routes.
- Do not edit `pom.xml` or `build.gradle`, and do not add dependencies.
- Run the tests (`mvn -B test` or `./gradlew test`) before you finish; every test must pass.
- Add your own repo-specific notes below.

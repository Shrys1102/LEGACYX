# Isolated Java 21 + Offline Maven Sandbox Runner (for M4 Compilation & M5 Differential Verification)
# Build: docker build -f docker/java-runner.Dockerfile -t legacyx-java-runner:latest .
# Run:   --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=64 --user 10001:10001
FROM maven:3.9.9-eclipse-temurin-21-alpine

LABEL org.opencontainers.image.title="legacyx-java-runner" \
      org.opencontainers.image.description="Isolated Java 21 + pre-warmed offline Maven sandbox runner for LEGACYX M4/M5"

# Pre-warm Maven compiler, resources, and JUnit Jupiter 5.11.4 plugins inside /opt/m2-repo
# so 'mvn -B -o -Dmaven.repo.local=/opt/m2-repo' succeeds under --network=none --read-only.
RUN mkdir -p /opt/m2-repo /tmp/warmup/src/main/java /tmp/warmup/src/test/java \
    && printf '<?xml version="1.0" encoding="UTF-8"?>\n\
<project xmlns="http://maven.apache.org/POM/4.0.0">\n\
  <modelVersion>4.0.0</modelVersion>\n\
  <groupId>com.legacyx.warmup</groupId>\n\
  <artifactId>warmup</artifactId>\n\
  <version>1.0.0</version>\n\
  <properties>\n\
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>\n\
    <maven.compiler.source>21</maven.compiler.source>\n\
    <maven.compiler.target>21</maven.compiler.target>\n\
  </properties>\n\
  <dependencies>\n\
    <dependency>\n\
      <groupId>org.junit.jupiter</groupId>\n\
      <artifactId>junit-jupiter</artifactId>\n\
      <version>5.11.4</version>\n\
      <scope>test</scope>\n\
    </dependency>\n\
  </dependencies>\n\
  <build>\n\
    <plugins>\n\
      <plugin>\n\
        <groupId>org.apache.maven.plugins</groupId>\n\
        <artifactId>maven-compiler-plugin</artifactId>\n\
        <version>3.13.0</version>\n\
      </plugin>\n\
      <plugin>\n\
        <groupId>org.apache.maven.plugins</groupId>\n\
        <artifactId>maven-surefire-plugin</artifactId>\n\
        <version>3.5.2</version>\n\
      </plugin>\n\
    </plugins>\n\
  </build>\n\
</project>\n' > /tmp/warmup/pom.xml \
    && printf 'public class Warmup { public static void main(String[] a) {} }\n' > /tmp/warmup/src/main/java/Warmup.java \
    && printf 'import org.junit.jupiter.api.Test; class WarmupTest { @Test void ok() {} }\n' > /tmp/warmup/src/test/java/WarmupTest.java \
    && mvn -B -f /tmp/warmup/pom.xml -Dmaven.repo.local=/opt/m2-repo dependency:go-offline test \
    && rm -rf /tmp/warmup \
    && chmod -R a+rX /opt/m2-repo

RUN addgroup -g 10001 sandbox \
    && adduser -D -u 10001 -G sandbox sandbox

RUN mkdir -p /work/src /work/in /work/target \
    && chown -R sandbox:sandbox /work

ENV TMPDIR=/work/target/tmp \
    HOME=/work/target/home \
    MAVEN_CONFIG=/work/target/.m2 \
    MAVEN_OPTS="-Djava.io.tmpdir=/work/target/tmp -Duser.home=/work/target/home"

USER sandbox
WORKDIR /work

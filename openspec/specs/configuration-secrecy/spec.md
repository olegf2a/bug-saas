# configuration-secrecy Specification

## Purpose

Defines how the service's configuration behaves with respect to secret values: configuration may
fail to load or may be observed in logs and diagnostics, but a secret value it holds must never be
exposed through either path.

## Requirements

### Requirement: Secret configuration values are withheld from error output
The system SHALL NOT include the value of a secret configuration item (such as a database
credential) in any error message produced when configuration fails to load or validate.

#### Scenario: Configuration fails to validate
- **GIVEN** configuration loading is attempted with a secret configuration item set to a value that
  fails validation
- **WHEN** the resulting error is raised
- **THEN** the error's text does not contain that value

### Requirement: Secret configuration values are withheld from logs and text representation
The system SHALL NOT reveal the value of a secret configuration item when the loaded configuration
is logged, printed, or otherwise converted to text. A masked placeholder SHALL appear in its place.

#### Scenario: Configuration object is logged
- **GIVEN** configuration has loaded successfully with a secret configuration item set
- **WHEN** that configuration is written to a log line or converted to a string
- **THEN** the secret item's value does not appear in the output, and a masked placeholder appears
  instead

#### Scenario: Configuration object is printed or repr'd
- **GIVEN** configuration has loaded successfully with a secret configuration item set
- **WHEN** the configuration object is passed to a function that renders its textual representation
- **THEN** the secret item's value does not appear in the rendered text

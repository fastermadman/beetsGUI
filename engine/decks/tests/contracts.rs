//! The engine reads and writes what contracts/ says.

use std::fs;
use std::path::PathBuf;

use decks::messages::{Command, State};
use serde_json::{Map, Value, json};

fn contract(name: &str) -> Value {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../contracts").join(name);
    serde_json::from_str(&fs::read_to_string(path).unwrap()).unwrap()
}

#[test]
fn the_state_is_the_example() {
    let example = contract("examples/engine_state.json");
    let state: State = serde_json::from_value(example.clone()).unwrap();
    assert_eq!(serde_json::to_value(state).unwrap(), example);
}

#[test]
fn every_command_is_understood() {
    let example: Command = serde_json::from_value(contract("examples/engine_command.json")).unwrap();
    assert_eq!(example, Command::Loop { deck: 0, beats: 4.0 });
    for shape in contract("engine_command.schema.json")["oneOf"].as_array().unwrap() {
        let kinds = &shape["properties"]["do"];
        for kind in kinds["enum"].as_array().cloned().unwrap_or(vec![kinds["const"].clone()]) {
            let mut command = Map::new();
            for (name, about) in shape["properties"].as_object().unwrap() {
                let value = match about["type"].as_str() {
                    _ if name == "do" => kind.clone(),
                    Some("integer") => json!(1),
                    Some("number") => json!(0.5),
                    Some("string") => json!("x"),
                    _ => json!(true),
                };
                command.insert(name.clone(), value);
            }
            serde_json::from_value::<Command>(Value::Object(command)).unwrap_or_else(|e| panic!("{kind}: {e}"));
        }
    }
}

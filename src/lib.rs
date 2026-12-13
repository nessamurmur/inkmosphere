//! Linux shell, journal and MCP transport for Inkmosphere.
pub use inkmosphere_core::{document, paper, selection};

pub mod agent;
pub mod connection;
pub mod mcp;
pub mod pages;
pub mod share;
pub mod sheet;
pub mod ui;
pub mod voice;

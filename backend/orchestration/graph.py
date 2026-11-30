            "execution_tool": "execution_tool",
            "response_agent": "response_agent",
            "handle_failure": "handle_failure",
        },
    )

    builder.add_conditional_edges(
        "approval_gate",
        route_after_approval_gate,
        {
            "pause_for_approval": "pause_for_approval",
            "execution_tool": "execution_tool",
            "response_agent": "response_agent",
        },
    )

    builder.add_edge("pause_for_approval", END)
    builder.add_conditional_edges(
        "execution_tool",
        lambda s: "handle_failure" if s.get("status") == "failed" else "response_agent",
        {
            "response_agent": "response_agent",
            "handle_failure": "handle_failure",
        },
    )
    builder.add_conditional_edges(
        "response_agent",
        lambda s: "handle_failure" if s.get("status") == "failed" else "save_memory",
        {
            "save_memory": "save_memory",
            "handle_failure": "handle_failure",
        },
    )
    builder.add_edge("save_memory", END)
    builder.add_edge("handle_failure", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())

import RootNode from "./nodes/RootNode";
import IterationNode from "./nodes/IterationNode";
import LLMNode from "./nodes/LLMNode";
import ToolNode from "./nodes/ToolNode";
import DreamNode from "./nodes/DreamNode";
import MemoryNode from "./nodes/MemoryNode";
import DefaultNode from "./nodes/DefaultNode";

export const nodeTypes = {
  root: RootNode,
  iteration: IterationNode,
  llm: LLMNode,
  tool: ToolNode,
  dream: DreamNode,
  memory: MemoryNode,
  other: DefaultNode,
};
